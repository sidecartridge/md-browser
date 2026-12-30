/**
 * File: download.h
 * Author: Diego Parrilla Santamaría
 * Date: January 20205
 * Copyright: 2025 - GOODDATA LABS SL
 * Description: Header for download wrapper
 */

#ifndef DOWNLOAD_H
#define DOWNLOAD_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "aconfig.h"
#include "constants.h"
#include "debug.h"
#include "ff.h"
#include "httpc/httpc.h"
#include "memfunc.h"
#include "network.h"

#define DOWNLOAD_BUFFLINE_SIZE 256
// GitHub redirects a release file to a signed address of about 950 characters
#define DOWNLOAD_URL_SIZE 2048
// As the web calls (MNGR_HTTPD_MAX_NAME_LEN): a space in an address takes three
#define DOWNLOAD_FILENAME_SIZE 128
#define DOWNLOAD_HOSTNAME_SIZE 128
#define DOWNLOAD_PROTOCOL_SIZE 16
#define DOWNLOAD_POLLING_INTERVAL_MS 100
#define DOWNLOAD_MAX_REDIRECT_HOPS 5

typedef enum {
  DOWNLOAD_STATUS_IDLE,
  DOWNLOAD_STATUS_REQUESTED,
  DOWNLOAD_STATUS_NOT_STARTED,
  DOWNLOAD_STATUS_STARTED,
  DOWNLOAD_STATUS_IN_PROGRESS,
  DOWNLOAD_STATUS_COMPLETED,
  DOWNLOAD_STATUS_FAILED
} download_status_t;

typedef enum {
  DOWNLOAD_POLL_CONTINUE,
  DOWNLOAD_POLL_ERROR,
  DOWNLOAD_POLL_COMPLETED
} download_poll_t;

typedef enum {
  DOWNLOAD_OK,
  DOWNLOAD_BASE64_ERROR,
  DOWNLOAD_PARSEJSON_ERROR,
  DOWNLOAD_PARSEMD5_ERROR,
  DOWNLOAD_CANNOTOPENFILE_ERROR,
  DOWNLOAD_CANNOTCLOSEFILE_ERROR,
  DOWNLOAD_FORCEDABORT_ERROR,
  DOWNLOAD_CANNOTSTARTDOWNLOAD_ERROR,
  DOWNLOAD_CANNOTREADFILE_ERROR,
  DOWNLOAD_CANNOTPARSEURL_ERROR,
  DOWNLOAD_MD5MISMATCH_ERROR,
  DOWNLOAD_CANNOTRENAMEFILE_ERROR,
  DOWNLOAD_CANNOTCREATE_CONFIG,
  DOWNLOAD_CANNOTDELETECONFIGSECTOR_ERROR
} download_err_t;

typedef struct {
  char protocol[DOWNLOAD_PROTOCOL_SIZE];
  char host[DOWNLOAD_HOSTNAME_SIZE];
  const char *uri;  // inside the current address
  uint16_t port;  // Explicit port from the URL, or 0 for the default
} download_url_components_t;

typedef struct {
  char filename[DOWNLOAD_FILENAME_SIZE];
} download_file_t;

// What a file of the public storage must turn out to be
typedef struct {
  char name[DOWNLOAD_FILENAME_SIZE];  // on the card
  uint32_t size;
  uint32_t crc;  // CRC-32, as zlib's
  bool replace;  // a file that already has the name
} download_expected_t;

/**
 * @brief Initiates the download by parsing the current URL, opening a temporary
 * file, and starting the HTTP client request for the file. Checks and prepares
 * the file system environment (e.g., clearing read-only attributes, handling
 * locked files) before initiating the asynchronous download.
 *
 * @return A download_err_t code indicating a successful start or a specific
 * error.
 */
download_err_t download_start();

/**
 * @brief Polls the download process by invoking the asynchronous context
 * routines. Processes incoming data packets and HTTP events. Periodically waits
 * for a defined interval to allow the download to progress until the process is
 * complete.
 *
 * @return DOWNLOAD_POLL_CONTINUE if download is in progress,
 * DOWNLOAD_POLL_COMPLETED when finished.
 */
download_poll_t download_poll(void);

/**
 * @brief Finalizes the download process by closing the temporary file and
 * releasing resources. Performs error handling during file closure and cleans
 * up HTTPS configurations if used.
 *
 * @return A download_err_t code indicating success or the specific error
 * encountered.
 */
download_err_t download_finish(void);

/**
 * @brief Gives a complete file its final name. A file that already has it is
 * set aside first and deleted last, so a power cut at any point leaves the old
 * file, the new one or both on the card, never neither.
 *
 * @param partial Path of the complete file, closed. Still there on failure.
 * @param path Path it must have.
 * @param mayReplace Whether a file with that path may be replaced.
 * @param error Set to what went wrong, for the user, on failure.
 * @return true when the file is in its place.
 */
bool download_moveIntoPlace(const char *partial, const char *path,
                            bool mayReplace, const char **error);

/**
 * @brief Retrieves the current status of the download process.
 *
 * @return The current download_status_t representing the state.
 */
download_status_t download_getStatus(void);

/**
 * @brief Updates the status of the download process.
 *
 * @param status New download_status_t value to set.
 */
void download_setStatus(download_status_t status);

/**
 * @brief Retrieves the current file path used in the download process.
 *
 * This path may represent the temporary file or a user-defined URL for
 * downloading.
 *
 * @return A pointer to a null-terminated string with the current file path.
 */
const char *download_getFilepath(void);

/**
 * @brief Sets the file path for the download process.
 *
 * Copies the supplied path into internal storage ensuring proper
 * null-termination.
 *
 * @param path A null-terminated string containing the new file path.
 */
void download_setFilepath(const char *path);

/**
 * @brief Provides access to the parsed components of the download URL.
 *
 * This includes protocol, hostname, and URI as extracted from the user-supplied
 * URL.
 *
 * @return A pointer to a download_url_components_t structure.
 */
const download_url_components_t *download_getUrlComponents(void);

/**
 * @brief Sets the download source URL.
 *
 * @param url The URL string to set for downloading.
 */
void download_setUrl(const char *url);

/**
 * @brief Retrieves the currently set download source URL.
 *
 * @return The current URL string.
 */
const char *download_getUrl(void);

/**
 * @brief Sets the destination folder for the download.
 *
 * @param folder The folder path where the file will be saved.
 */
void download_setDstFolder(const char *folder);

/**
 * @brief Retrieves the currently set destination folder.
 *
 * @return The current folder path.
 */
const char *download_getDstFolder(void);

/**
 * @brief Says what the next download must be, or NULL when nobody knows: then
 * the name comes from the server or the URL, a file with that name is replaced,
 * and only the transfer itself is checked. Call it before every request.
 */
void download_setExpected(const download_expected_t *expected);

/**
 * @brief The number of the last request, and of the last one whose file
 * reached the card under its final name. They count from 1 at each boot.
 */
uint32_t download_getRequestId(void);
uint32_t download_getDoneId(void);

/** @brief Bytes received so far of the current or last download. */
uint32_t download_getReceived(void);

const char *download_getErrorString();

#endif  // DOWNLOAD_H