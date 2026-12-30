/**
 * File: download.c
 * Author: Diego Parrilla Santamaría
 * Date: February 2025
 * Copyright: 2025 - GOODDATA LABS
 * Description: Download files. Wrapper for HTTP and SD card.
 */

#include "download.h"

#include <ctype.h>
#include <strings.h>

#include "miniz.h"

// The end of the name of a file that is still arriving
#define DOWNLOAD_TEMP_SUFFIX ".downloading"

#define DOWNLOAD_NOT_AS_LISTED \
  "The file did not arrive as listed: reload the page and try again"

// Download
static FIL file;
static download_status_t downloadStatus = DOWNLOAD_STATUS_IDLE;
static HTTPC_REQUEST_T request = {0};
static download_url_components_t components;
static download_file_t fileUrl;
static char url[DOWNLOAD_URL_SIZE] = {0};
static char dst_folder[DOWNLOAD_BUFFLINE_SIZE] = {0};
static char filepath[DOWNLOAD_BUFFLINE_SIZE] = {0};
static int lastHttpStatus = 0;       // Last HTTP status seen (0 = none yet)
static bool httpStatusFailed = false;  // Failure caused by a non-2xx status
static const char *downloadErrorOverride = NULL;  // Specific error message
static int redirectHops = 0;          // Redirects followed for this download
static bool redirectPending = false;  // url is a Location target to request
static char dispositionName[DOWNLOAD_FILENAME_SIZE] = {0};
// The address's own name does not fit in fileUrl.filename
static bool urlNameTooLong = false;
static download_expected_t expected = {0};
static bool hasExpected = false;
static uint32_t announcedBytes = UINT32_MAX;  // UINT32_MAX: not said
static uint32_t receivedBytes = 0;
static uint32_t receivedCrc = 0;
static uint32_t requestId = 0;
static uint32_t doneId = 0;

// Build "<folder>/<name><suffix>". False when it does not fit: a path is never
// cut short.
static bool buildPath(char *out, size_t outLen, const char *name,
                      const char *suffix) {
  int len = snprintf(out, outLen, "%s/%s%s", dst_folder, name, suffix);
  return len > 0 && (size_t)len < outLen;
}

bool download_moveIntoPlace(const char *partial, const char *path,
                            bool mayReplace, const char **error) {
  FILINFO there;
  bool replacing = f_stat(path, &there) == FR_OK;
  if (replacing && (there.fattrib & AM_DIR)) {
    *error = "A folder already has that name";
    return false;
  }
  if (replacing && !mayReplace) {
    *error = "A file with that name already exists";
    return false;
  }
  char *oldPath = NULL;
  if (replacing) {
    size_t size = strlen(path) + sizeof(".old");
    oldPath = malloc(size);
    if (oldPath == NULL) {
      *error = "Out of memory";
      return false;
    }
    snprintf(oldPath, size, "%s.old", path);
    if (f_rename(path, oldPath) != FR_OK) {
      // A ".old" already there may be all that a power cut left of a file
      *error = f_stat(oldPath, NULL) == FR_OK
                   ? "Rename or delete the old file ending in .old first"
                   : "Cannot replace the file that has that name";
      free(oldPath);
      return false;
    }
  }
  FRESULT res = f_rename(partial, path);
  if (res != FR_OK) {
    DPRINTF("Rename to %s failed: %i\n", path, res);
    *error = "Cannot rename file";
    if (replacing) {
      f_rename(oldPath, path);
    }
  } else if (replacing) {
    f_chmod(oldPath, 0, AM_RDO);
    f_unlink(oldPath);
  }
  free(oldPath);
  return res == FR_OK;
}

// Close and remove the partial file after a failed transfer so no partial or
// bogus content (error pages, redirect stubs) is left behind.
static void cleanupFailedDownloadFile(void) {
  f_close(&file);
  if (filepath[0] != '\0') {
    f_unlink(filepath);
  }
}

// Find a header (case-insensitive name match at line start) in the raw
// response headers and copy its value into out. Returns false if absent,
// empty or too long.
static bool findHeaderValue(const char *headers, const char *name, char *out,
                            size_t outLen) {
  size_t nameLen = strlen(name);
  const char *line = headers;
  while (line != NULL && *line != '\0') {
    if (strncasecmp(line, name, nameLen) == 0) {
      const char *value = line + nameLen;
      while (*value == ' ' || *value == '\t') {
        value++;
      }
      size_t len = strcspn(value, "\r\n");
      if (len == 0 || len >= outLen) {
        return false;
      }
      memcpy(out, value, len);
      out[len] = '\0';
      return true;
    }
    line = strstr(line, "\r\n");
    if (line != NULL) {
      line += 2;
    }
  }
  return false;
}

// Extract a usable filename from a Content-Disposition value
// ('attachment; filename="GAME.ST"'), sanitized for FatFs. Returns false
// when no plain filename= parameter is present (RFC 5987 filename*= is
// not supported).
static bool parseDispositionFilename(const char *value, char *out,
                                     size_t outLen) {
  const char *param = value;
  while ((param = strstr(param, "ilename=")) != NULL) {
    // Case-insensitive match of "filename=" that is not "filename*="
    if ((param > value) && (tolower((unsigned char)param[-1]) == 'f')) {
      const char *name = param + 8;
      char quote = (*name == '"') ? '"' : '\0';
      if (quote) {
        name++;
      }
      size_t len = quote ? strcspn(name, "\"") : strcspn(name, "; \t");
      if (len == 0 || len >= outLen) {
        return false;
      }
      memcpy(out, name, len);
      out[len] = '\0';
      // Drop any path component and neutralize FAT-illegal characters
      const char *base = strrchr(out, '/');
      if (base == NULL) {
        base = strrchr(out, '\\');
      }
      if (base != NULL) {
        memmove(out, base + 1, strlen(base + 1) + 1);
      }
      for (char *c = out; *c != '\0'; c++) {
        if ((unsigned char)*c < ' ' || *c == 0x7F ||
            strchr("\\/:*?\"<>|", *c) != NULL) {
          *c = '_';
        }
      }
      // Nothing but dots and spaces is no name: the URL's is used
      return out[strspn(out, ". ")] != '\0';
    }
    param++;
  }
  return false;
}

// Replace the address with a Location value, resolved against the request that
// produced it: a full address as it is, "/path" on the same host, and "path"
// beside the current file. False when it does not fit: half an address is
// another one.
static bool followLocation(const char *location) {
  size_t keep = 0;
  // "://" may also be in the query of a relative address
  if (strncmp(location, "//", 2) == 0) {
    keep = strcspn(url, ":") + 1;
  } else if (strncmp(location + strcspn(location, ":/?#"), "://", 3) != 0) {
    keep = components.uri - url;
    if (location[0] != '/') {
      size_t path = strcspn(components.uri, "?#");
      while (path > 0 && components.uri[path - 1] != '/') {
        path--;
      }
      keep += path;
    }
  }
  if (keep + strlen(location) >= sizeof(url)) {
    return false;
  }
  strcpy(url + keep, location);
  return true;
}

// Parses a URL into its components and extracts the file name.
static int parseUrl(const char *url, download_url_components_t *components,
                    download_file_t *file) {
  if (!url || !components || !file) {
    return -1;  // Invalid arguments.
  }

  // Initialize the output structures.
  memset(components, 0, sizeof(download_url_components_t));
  memset(file, 0, sizeof(download_file_t));

  // Find the protocol separator "://"
  const char *protocolEnd = strstr(url, "://");
  if (!protocolEnd) {
    return -1;  // Invalid URL format.
  }

  size_t protocolLen = protocolEnd - url;
  if (protocolLen >= sizeof(components->protocol)) {
    return -1;  // Protocol too long.
  }
  strncpy(components->protocol, url, protocolLen);
  components->protocol[protocolLen] = '\0';

  // The host begins after "://"
  const char *hostStart = protocolEnd + 3;
  // Find the start of the URI (first slash after host_start)
  const char *uriStart = strchr(hostStart, '/');
  size_t hostLen;

  if (uriStart) {
    hostLen = uriStart - hostStart;
    if (hostLen >= sizeof(components->host)) {
      return -1;  // Host too long.
    }
    strncpy(components->host, hostStart, hostLen);
    components->host[hostLen] = '\0';

    // The URI, including the leading '/'
    components->uri = uriStart;
  } else {
    // No URI; host is the rest of the URL.
    strncpy(components->host, hostStart, sizeof(components->host) - 1);
    components->host[sizeof(components->host) - 1] = '\0';
    components->uri = hostStart + strlen(hostStart);
  }

  // Split an explicit port off the host ("host:8000"), 0 = default
  char *portSep = strchr(components->host, ':');
  if (portSep != NULL) {
    components->port = (uint16_t)atoi(portSep + 1);
    *portSep = '\0';
  }

  // Extract the filename from the URI.
  // It is what follows the last '/', without the query or the fragment, which
  // may hold a '/' too.
  size_t pathLen = strcspn(components->uri, "?#");
  size_t nameLen = 0;
  while (nameLen < pathLen && components->uri[pathLen - nameLen - 1] != '/') {
    nameLen++;
  }
  urlNameTooLong = nameLen >= sizeof(file->filename);
  snprintf(file->filename, sizeof(file->filename), "%.*s", (int)nameLen,
           components->uri + pathLen - nameLen);
  if (file->filename[0] == '\0') {
    // If no filename is found, you might decide to use a default name.
    strncpy(file->filename, "default.bin", sizeof(file->filename) - 1);
    file->filename[sizeof(file->filename) - 1] = '\0';
  }

  return 0;  // Success.
}

// End a transfer from its receive callback. lwIP tells the result callback,
// which removes the partial file, before this returns; ERR_ABRT then says that
// the connection is gone. Without the abort it would live on, and its end
// would fall on the next download.
static err_t abortTransfer(struct altcp_pcb *conn, struct pbuf *ptr) {
  downloadStatus = DOWNLOAD_STATUS_FAILED;
  pbuf_free(ptr);  // The recv callback owns the pbuf
#if FMANAGER_DOWNLOAD_HTTPS == 1
  altcp_abort(conn);
#else
  tcp_abort(conn);
#endif
  return ERR_ABRT;
}

// Save body to file
static err_t httpClientReceiveFileFn(__unused void *arg,
                                     struct altcp_pcb *conn,
                                     struct pbuf *ptr, err_t err) {
  // Check for null input or errors
  if (ptr == NULL) {
    DPRINTF("End of data or connection closed by the server.\n");
    downloadStatus = DOWNLOAD_STATUS_COMPLETED;
    return ERR_OK;  // Signal the connection closure
  }

  if (err != ERR_OK) {
    DPRINTF("Error receiving file: %i\n", err);
    return abortTransfer(conn, ptr);
  }

  // Straight from the network's buffers. After a lost packet all that waited
  // for it comes at once, up to a whole window: there is no memory for a copy
  FRESULT res = FR_OK;
  UINT bytesWritten = 0;
  for (struct pbuf *part = ptr; part != NULL && res == FR_OK;
       part = part->next) {
    UINT written = 0;
    res = f_write(&file, part->payload, part->len, &written);
    bytesWritten += written;
    if (hasExpected) {
      receivedCrc = (uint32_t)mz_crc32(
          receivedCrc, (const unsigned char *)part->payload, part->len);
    }
    if (written != part->len) break;
  }
  receivedBytes += ptr->tot_len;

  // Check for file write errors
  if (res != FR_OK || bytesWritten != ptr->tot_len) {
    DPRINTF("Error writing to file: %i\n", res);
    downloadErrorOverride = (res == FR_OK) ? "The microSD card is full"
                                           : "Cannot write to the microSD card";
    return abortTransfer(conn, ptr);
  }

  // Acknowledge that we received the data
#if FMANAGER_DOWNLOAD_HTTPS == 1
  altcp_recved(conn, ptr->tot_len);
#else
  tcp_recved(conn, ptr->tot_len);
#endif

  // Free the pbuf
  pbuf_free(ptr);

  downloadStatus = DOWNLOAD_STATUS_IN_PROGRESS;
  return ERR_OK;
}

// Function to parse headers and check Content-Length
static err_t httpClientHeaderCheckSizeFn(__unused httpc_state_t *connection,
                                         __unused void *arg, struct pbuf *hdr,
                                         u16_t hdrLen,
                                         __unused u32_t contentLen) {
  char *headerData = malloc(hdrLen + 1);

  if (headerData == NULL) {
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return ERR_MEM;  // Memory allocation failed
  }

  // Copy header data into a buffer for parsing
  pbuf_copy_partial(hdr, headerData, hdrLen, 0);
  headerData[hdrLen] = '\0';  // Null-terminate the string

  // Parse the HTTP status from the status line ("HTTP/1.x NNN ...").
  // lwIP delivers the headers pbuf from the first byte of the response.
  int httpStatus = 0;
  if (strncmp(headerData, "HTTP/", 5) == 0) {
    const char *statusStart = strchr(headerData, ' ');
    if (statusStart != NULL) {
      httpStatus = atoi(statusStart + 1);
    }
  }
  lastHttpStatus = httpStatus;

  // Redirect statuses: capture the Location target and abort this
  // transfer; download_poll re-issues the request to the new URL (D-03).
  if (httpStatus == 301 || httpStatus == 302 || httpStatus == 303 ||
      httpStatus == 307 || httpStatus == 308) {
    if (redirectHops >= DOWNLOAD_MAX_REDIRECT_HOPS) {
      DPRINTF("Redirect limit (%d) exceeded\n", DOWNLOAD_MAX_REDIRECT_HOPS);
      downloadErrorOverride = "Too many redirects";
      // Fall through to the non-2xx abort below.
    } else {
      char *location = malloc(DOWNLOAD_URL_SIZE);
      redirectPending = location != NULL &&
                        findHeaderValue(headerData, "Location:", location,
                                        DOWNLOAD_URL_SIZE) &&
                        followLocation(location);
      free(location);
      if (redirectPending) {
        DPRINTF("HTTP %d redirect to: %s\n", httpStatus, url);
        free(headerData);
        return ERR_ABRT;  // Abort the body; poll follows the redirect
      }
      DPRINTF("HTTP %d without usable Location header\n", httpStatus);
      // Fall through to the non-2xx abort below.
    }
  }

  // Only 200, and 203 from a proxy, carry the requested content; 204, for
  // one, has none. Abort anything else
  // before the body is delivered, so an error page is never written to
  // the destination file. Returning non-OK makes lwIP close the
  // connection with HTTPC_RESULT_LOCAL_ABORT.
  if (httpStatus != 200 && httpStatus != 203) {
    DPRINTF("HTTP status %d: aborting transfer before body\n", httpStatus);
    free(headerData);
    httpStatusFailed = true;
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return ERR_ABRT;
  }

  // lwIP hands over a chunked body as it comes, with its framing inside
  char value[32];
  if (findHeaderValue(headerData, "Transfer-Encoding:", value,
                      sizeof(value)) &&
      strcasecmp(value, "identity") != 0) {
    DPRINTF("Transfer-Encoding: %s\n", value);
    free(headerData);
    downloadErrorOverride = "The server sends this file in an unsupported way";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return ERR_ABRT;
  }

  // lwIP only knows "Content-Length" written like that; servers may write it
  // in lower case
  if (findHeaderValue(headerData, "Content-Length:", value, sizeof(value))) {
    announcedBytes = (uint32_t)strtoul(value, NULL, 10);
  }

  // Nothing to receive when the size already says it is another file
  if (hasExpected && announcedBytes != UINT32_MAX &&
      announcedBytes != expected.size) {
    DPRINTF("%u bytes instead of %u\n", (unsigned)announcedBytes,
            (unsigned)expected.size);
    free(headerData);
    downloadErrorOverride = DOWNLOAD_NOT_AS_LISTED;
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return ERR_ABRT;
  }

  // The server may name the file explicitly (RFC 6266); it wins over the
  // URL-derived name. Applied by a rename in download_finish.
  char disposition[DOWNLOAD_BUFFLINE_SIZE];
  if (findHeaderValue(headerData, "Content-Disposition:", disposition,
                      sizeof(disposition))) {
    if (parseDispositionFilename(disposition, dispositionName,
                                 sizeof(dispositionName))) {
      DPRINTF("Content-Disposition filename: %s\n", dispositionName);
    } else {
      dispositionName[0] = '\0';
    }
  }

  // Cut, it could be the name of another file, and replace it
  if (!hasExpected && dispositionName[0] == '\0' && urlNameTooLong) {
    free(headerData);
    downloadErrorOverride = "The name of the file is too long";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return ERR_ABRT;
  }

  free(headerData);  // Free allocated memory
  downloadStatus = DOWNLOAD_STATUS_IN_PROGRESS;
  return ERR_OK;  // Header check passed
}

static void httpClientResultCompleteFn(__unused void *arg,
                                       httpc_result_t httpcResult,
                                       u32_t rxContentLen, u32_t srvRes,
                                       err_t err) {
  DPRINTF("Request complete: result %d len %u server_response %u err %d\n",
          httpcResult, rxContentLen, srvRes, err);

  // A pending redirect is not a failure: the transfer was aborted on
  // purpose to follow the Location target. Drop the (empty) destination
  // file; download_poll re-issues the request.
  if (redirectPending) {
    cleanupFailedDownloadFile();
    downloadStatus = DOWNLOAD_STATUS_IN_PROGRESS;
    return;
  }

  // Belt and braces: even if the headers callback did not run (or missed
  // the status), a non-2xx server response is a failure.
  bool statusOk = (srvRes >= 200 && srvRes < 300);
  if (!statusOk && srvRes != 0) {
    lastHttpStatus = (int)srvRes;
    httpStatusFailed = true;
  }

  // httpcResult tells a transfer the server cut short, or a timeout, which
  // both arrive with err == ERR_OK.
  if (httpcResult == HTTPC_RESULT_OK && err == ERR_OK && statusOk &&
      downloadStatus != DOWNLOAD_STATUS_FAILED) {
    downloadStatus = DOWNLOAD_STATUS_COMPLETED;
  } else {
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    if (downloadErrorOverride == NULL && !httpStatusFailed) {
      if (httpcResult == HTTPC_RESULT_ERR_TIMEOUT) {
        downloadErrorOverride = "The server stopped answering";
      } else if (httpcResult == HTTPC_RESULT_ERR_CONNECT ||
                 httpcResult == HTTPC_RESULT_ERR_HOSTNAME) {
        downloadErrorOverride = "Cannot reach the server";
      } else if (httpcResult == HTTPC_RESULT_ERR_CLOSED ||
                 httpcResult == HTTPC_RESULT_ERR_CONTENT_LEN) {
        downloadErrorOverride = "The server ended the connection too soon";
      }
    }
    // Runs in the cooperative poll context (same thread as the main
    // loop), so FatFs access is safe here.
    cleanupFailedDownloadFile();
  }
}

download_err_t download_start() {
  // Download the app binary from the URL in the app_info struct
  // The binary is saved to the SD card in the folder
  // The binary is downloaded using the HTTP client
  // The binary is saved to the SD card

  // Get the components of a url
  if (parseUrl(url, &components, &fileUrl) != 0) {
    DPRINTF("Error parsing URL\n");
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTPARSEURL_ERROR;
  }

#if FMANAGER_DOWNLOAD_HTTPS == 1
  // Only http and https are supported; the TLS decision itself is made
  // at request setup below.
  if (strcasecmp(components.protocol, "http") != 0 &&
      strcasecmp(components.protocol, "https") != 0) {
    DPRINTF("Unsupported URL scheme: %s\n", components.protocol);
    downloadErrorOverride = "Unsupported URL scheme";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR;
  }
#else
  // This build downloads over plain HTTP only. Fail clearly instead of
  // silently fetching an https:// target over port 80 (either a direct
  // URL or a cross-scheme redirect Location).
  if (strcasecmp(components.protocol, "http") != 0) {
    DPRINTF("Unsupported URL scheme: %s\n", components.protocol);
    downloadErrorOverride = "HTTPS not supported by this firmware build";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR;
  }
#endif

  // Reset the failure latches for this attempt. The filename is derived
  // from the URL of this hop, so after redirects it reflects the final
  // target (browser behavior, D-03); Content-Disposition can still
  // override it at finish.
  lastHttpStatus = 0;
  httpStatusFailed = false;
  dispositionName[0] = '\0';
  announcedBytes = UINT32_MAX;
  receivedBytes = 0;
  receivedCrc = MZ_CRC32_INIT;
  if (hasExpected) {
    snprintf(fileUrl.filename, sizeof(fileUrl.filename), "%s", expected.name);
  }

  // Download next to the final name, which download_finish gives it: until
  // then a file that already has that name stays as it is.
  char filename[DOWNLOAD_BUFFLINE_SIZE] = {0};
  if (!buildPath(filename, sizeof(filename), fileUrl.filename,
                 DOWNLOAD_TEMP_SUFFIX)) {
    downloadErrorOverride = "The folder and the file name are too long";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTOPENFILE_ERROR;
  }
  snprintf(filepath, sizeof(filepath), "%s", filename);

  // Close any previously open handle
  DPRINTF("Closing any previously open file\n");
  f_close(&file);

  // Clear read-only attribute if necessary
  DPRINTF("Clearing read-only attribute, if any\n");
  f_chmod(filename, 0, AM_RDO);

  // Open file for writing or create if it doesn't exist
  DPRINTF("Opening file for writing\n");
  FRESULT res = f_open(&file, filename, FA_WRITE | FA_CREATE_ALWAYS);
  if (res == FR_LOCKED) {
    DPRINTF("File is locked. Attempting to resolve...\n");

    // Try to remove the file and create it again
    DPRINTF("Removing file and creating again\n");
    res = f_unlink(filename);
    if (res == FR_OK || res == FR_NO_FILE) {
      DPRINTF("File removed. Creating again\n");
      res = f_open(&file, filename, FA_WRITE | FA_CREATE_ALWAYS);
    }
  }

  if (res != FR_OK) {
    DPRINTF("Error opening file %s: %i\n", filename, res);
    downloadErrorOverride = "Cannot write to that folder of the microSD card";
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTOPENFILE_ERROR;
  }

  downloadStatus = DOWNLOAD_STATUS_STARTED;

  request.url = components.uri;
  request.hostname = components.host;
  request.port = components.port;  // 0 lets httpc pick the default
  DPRINTF("HOST: %s. PORT: %u. URI: %s\n", components.host, components.port,
          components.uri);
  request.headers_fn = httpClientHeaderCheckSizeFn;
  request.recv_fn = httpClientReceiveFileFn;
  request.result_fn = httpClientResultCompleteFn;
  DPRINTF("Downloading: %s\n", request.url);
#if FMANAGER_DOWNLOAD_HTTPS == 1
  // Runtime scheme selection: https negotiates TLS, http stays plain.
  // The client TLS config holds no per-connection state, so it is
  // created once and shared by every https download (never freed).
  if (strcasecmp(components.protocol, "https") == 0) {
    static struct altcp_tls_config *tlsConfig = NULL;
    if (tlsConfig == NULL) {
      tlsConfig = altcp_tls_create_config_client(NULL, 0);
    }
    if (tlsConfig == NULL) {
      DPRINTF("Cannot create the TLS client configuration\n");
      downloadErrorOverride = "Cannot initialize HTTPS";
      downloadStatus = DOWNLOAD_STATUS_FAILED;
      cleanupFailedDownloadFile();
      return DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR;
    }
    request.tls_config = tlsConfig;
    DPRINTF("Download with HTTPS\n");
  } else {
    request.tls_config = NULL;
    DPRINTF("Download with HTTP\n");
  }
#else
  DPRINTF("Download with HTTP\n");
#endif
  int result = http_client_request_async(cyw43_arch_async_context(), &request);
  if (result != 0) {
    DPRINTF("Error initializing the download: %i\n", result);
    cleanupFailedDownloadFile();
    downloadStatus = DOWNLOAD_STATUS_FAILED;
    return DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR;
  }
  return DOWNLOAD_OK;
}

download_poll_t download_poll() {
  if (!request.complete) {
    async_context_poll(cyw43_arch_async_context());
    async_context_wait_for_work_ms(cyw43_arch_async_context(),
                                   DOWNLOAD_POLLING_INTERVAL_MS);
    // A failure latched by the callbacks must survive the polling loop.
    if (downloadStatus != DOWNLOAD_STATUS_FAILED) {
      downloadStatus = DOWNLOAD_STATUS_IN_PROGRESS;
    }
    return DOWNLOAD_POLL_CONTINUE;
  }
  if (downloadStatus == DOWNLOAD_STATUS_FAILED) {
    return DOWNLOAD_POLL_ERROR;
  }
  if (redirectPending) {
    // Follow the redirect from the main-loop context: the previous
    // connection is fully closed once request.complete is set.
    redirectPending = false;
    redirectHops++;
    DPRINTF("Following redirect %d/%d\n", redirectHops,
            DOWNLOAD_MAX_REDIRECT_HOPS);
    if (download_start() != DOWNLOAD_OK) {
      downloadStatus = DOWNLOAD_STATUS_FAILED;
      return DOWNLOAD_POLL_ERROR;
    }
    return DOWNLOAD_POLL_CONTINUE;
  }
  downloadStatus = DOWNLOAD_STATUS_COMPLETED;
  return DOWNLOAD_POLL_COMPLETED;
}

download_err_t download_finish() {
  // Close the file
  int res = f_close(&file);
  if (res != FR_OK) {
    DPRINTF("Error closing tmp file: %i\n", res);
    f_unlink(filepath);
    return DOWNLOAD_CANNOTCLOSEFILE_ERROR;
  }
  DPRINTF("Downloaded.\n");

  if (downloadStatus != DOWNLOAD_STATUS_COMPLETED) {
    DPRINTF("Error downloading: %i\n", downloadStatus);
    return DOWNLOAD_FORCEDABORT_ERROR;
  }

  if (announcedBytes != UINT32_MAX && receivedBytes != announcedBytes) {
    DPRINTF("%u bytes of %u\n", (unsigned)receivedBytes,
            (unsigned)announcedBytes);
    f_unlink(filepath);
    return DOWNLOAD_FORCEDABORT_ERROR;
  }

  if (hasExpected &&
      (receivedBytes != expected.size || receivedCrc != expected.crc)) {
    DPRINTF("%u bytes, CRC-32 %08X\n", (unsigned)receivedBytes,
            (unsigned)receivedCrc);
    f_unlink(filepath);
    downloadErrorOverride = DOWNLOAD_NOT_AS_LISTED;
    return DOWNLOAD_FORCEDABORT_ERROR;
  }

  // The server-provided name (Content-Disposition) wins over the URL's
  char finalPath[DOWNLOAD_BUFFLINE_SIZE];
  downloadErrorOverride = "Cannot rename file";
  if (!buildPath(finalPath, sizeof(finalPath),
                 !hasExpected && dispositionName[0] != '\0'
                     ? dispositionName
                     : fileUrl.filename,
                 "") ||
      !download_moveIntoPlace(filepath, finalPath,
                              !hasExpected || expected.replace,
                              &downloadErrorOverride)) {
    f_unlink(filepath);
    return DOWNLOAD_CANNOTRENAMEFILE_ERROR;
  }
  downloadErrorOverride = NULL;
  DPRINTF("File downloaded\n");
  doneId = requestId;

  return DOWNLOAD_OK;
}

download_status_t download_getStatus() { return downloadStatus; }

void download_setStatus(download_status_t status) {
  if (status == DOWNLOAD_STATUS_REQUESTED) {
    // A new user-initiated download starts a fresh redirect chain
    requestId++;
    receivedBytes = 0;
    redirectHops = 0;
    redirectPending = false;
    downloadErrorOverride = NULL;
  }
  downloadStatus = status;
}

// Add setter and getter for download URL and destination folder
void download_setUrl(const char *u) {
  strncpy(url, u, sizeof(url) - 1);
  url[sizeof(url) - 1] = '\0';
}

const char *download_getUrl(void) { return url; }

void download_setDstFolder(const char *d) {
  strncpy(dst_folder, d, sizeof(dst_folder) - 1);
  dst_folder[sizeof(dst_folder) - 1] = '\0';
}

const char *download_getDstFolder(void) { return dst_folder; }

void download_setExpected(const download_expected_t *e) {
  hasExpected = e != NULL;
  if (hasExpected) {
    expected = *e;
  }
}

uint32_t download_getRequestId(void) { return requestId; }

uint32_t download_getDoneId(void) { return doneId; }

uint32_t download_getReceived(void) { return receivedBytes; }

const download_url_components_t *download_getUrlComponents() {
  return &components;
}

const char *download_getErrorString() {
  static char httpErrMsg[32];
  if (downloadErrorOverride != NULL) {
    return downloadErrorOverride;
  }
  if (httpStatusFailed && lastHttpStatus != 0) {
    snprintf(httpErrMsg, sizeof(httpErrMsg), "HTTP error %d", lastHttpStatus);
    return httpErrMsg;
  }
  switch (downloadStatus) {
    case DOWNLOAD_OK:
      return "No error";
    case DOWNLOAD_BASE64_ERROR:
      return "Error decoding base64";
    case DOWNLOAD_PARSEJSON_ERROR:
      return "Error parsing JSON";
    case DOWNLOAD_PARSEMD5_ERROR:
      return "Error parsing MD5";
    case DOWNLOAD_CANNOTOPENFILE_ERROR:
      return "Cannot open file";
    case DOWNLOAD_CANNOTCLOSEFILE_ERROR:
      return "Cannot close file";
    case DOWNLOAD_FORCEDABORT_ERROR:
      return "Download aborted";
    case DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR:
      return "Cannot start download";
    case DOWNLOAD_CANNOTREADFILE_ERROR:
      return "Cannot read file";
    case DOWNLOAD_CANNOTPARSEURL_ERROR:
      return "Cannot parse URL";
    case DOWNLOAD_MD5MISMATCH_ERROR:
      return "MD5 mismatch";
    case DOWNLOAD_CANNOTRENAMEFILE_ERROR:
      return "Cannot rename file";
    case DOWNLOAD_CANNOTCREATE_CONFIG:
      return "Cannot create configuration";
    case DOWNLOAD_CANNOTDELETECONFIGSECTOR_ERROR:
      return "Cannot delete configuration sector";
    default:
      return "Unknown error";
  }
}
