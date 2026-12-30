#!/usr/bin/env python3
"""content_server.py: the public storage's files served from this computer, slow and failing on demand.

    python3 tools/dev/content_server.py [--root build/content] [--bind 127.0.0.1] [--port 8080]
                                        [--latency-ms 0] [--kbps 0] [--first-byte-ms 0]
                                        [--drop-rate 0]

Serves the files under --root by path (tools/dev/make_content.py's made-up storage, or a copy of real
files from tools/dev/fetch_content.py: v2/console/INDEX/B.IDX, ...) as the public host does: with
Access-Control-Allow-Origin, since the pages read the catalogue from the user's browser. From
md-console's tools/dev, with that header added. Standard library only.

Knobs, for every request (set at start, or changed while it runs, see /_knobs):
  --latency-ms N     wait N ms before answering (a request's round trip)
  --kbps N           send the body at N KB/s (0: as fast as possible)
  --first-byte-ms N  wait N ms after the headers before the first byte of the body
  --drop-rate P      close the connection halfway through the body with probability P (0..1)

Failures for one file, by a prefix on its path (any served path):
  /_404/<path>        404 with an HTML body
  /_500/<path>        500
  /_html200/<path>    200 with an HTML error page (a captive portal's): never content
  /_truncated/<path>  the headers promise the whole file, half of it comes, then the end
  /_stall/<path>      the headers and a little of the body, then nothing until the client gives up
  /_drop/<path>       the connection closed halfway through the body
  /_slow/<path>       the file at 4 KB/s, whatever --kbps says
  /_redirect/<path>   302 to /<path> (a host-relative Location; with ?host=1, //host/<path>); with ?pad=N, N characters
                      longer, as a signed address is
  /_chunked/<path>    the file with Transfer-Encoding: chunked (a client that saves the body
                      as it comes must refuse it, or the framing ends up in the file)
  /_lowercase/<path>  as _truncated, with the header's name in lower case
  /_204/<path>        204 No Content
  /_named/<path>?name=X   the file, with X as its name in Content-Disposition
  /_direct/<path>     the file as it is, whatever the fail knob says

  /_knobs?latency=250&kbps=150&first_byte=0&drop=0.1   change the knobs (any of them); answers them
  /_knobs?fail=404     every request without a prefix fails as that prefix would (404, 500,
                       html200, truncated, stall, drop, slow, chunked, redirect: a redirect goes to
                       /_direct/<path>); fail= (empty) ends it. For a client whose paths are fixed.
  /_knobs?fail=stall&only=NEW.IDX   the same, only for the paths with that end
  /_knobs                                              answers the knobs as they are

Plain HTTP only, as the storage is read. Every request is
logged to stdout and tools/dev/logs/content_server.log (time, client, path, status, bytes sent,
milliseconds), so a test can read back what was asked for and when.
"""

from __future__ import annotations

from __future__ import annotations

import argparse
import datetime
import os
import random
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
LOG = HERE / "logs" / "content_server.log"
FAILURES = ("_404", "_500", "_html200", "_truncated", "_stall", "_drop", "_slow", "_redirect",
            "_chunked", "_lowercase", "_204", "_named", "_direct")
HTML_ERROR = (b"<!DOCTYPE html><html><head><title>Sign in</title></head>"
              b"<body><h1>Please sign in to the network</h1></body></html>\n")
LOG_LOCK = threading.Lock()


class Knobs:
    def __init__(self, latency_ms=0, kbps=0, first_byte_ms=0, drop_rate=0.0):
        self.latency_ms, self.kbps, self.first_byte_ms, self.drop_rate = latency_ms, kbps, first_byte_ms, drop_rate
        self.fail = ""
        self.only = ""
        self.lock = threading.Lock()

    def set(self, query: dict) -> None:
        with self.lock:
            if "latency" in query: self.latency_ms = int(query["latency"][0])
            if "kbps" in query: self.kbps = int(query["kbps"][0])
            if "first_byte" in query: self.first_byte_ms = int(query["first_byte"][0])
            if "drop" in query: self.drop_rate = float(query["drop"][0])
            if "fail" in query:
                name = query.get("fail", [""])[0]
                if name and f"_{name}" not in FAILURES:
                    raise ValueError(f"unknown failure: {name}")
                self.fail = name
                self.only = query.get("only", [""])[0]

    def text(self) -> bytes:
        with self.lock:
            return (f"latency={self.latency_ms} kbps={self.kbps} first_byte={self.first_byte_ms} "
                    f"drop={self.drop_rate} fail={self.fail}\n").encode()


def make_handler(root: Path, knobs: Knobs, log_file, echo: bool = True):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "content/1"

        def log(self, code: int, sent: int, started: float) -> None:
            line = (f"{datetime.datetime.now().isoformat(timespec='milliseconds')} {self.client_address[0]} "
                    f"{self.command} {self.path} {code} {sent} {int((time.monotonic() - started) * 1000)}ms")
            with LOG_LOCK:
                if echo:
                    print(line, flush=True)
                log_file.write(line + "\n"); log_file.flush()

        def end_headers(self) -> None:
            if self.headers.get("Origin"):  # only then, as the public host
                self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def headers_only(self, code: int, length: int, ctype: str, size="Content-Length", name=None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header(size, str(length))
            if name is not None:
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Connection", "close")
            self.end_headers()

        def plain(self, code: int, body: bytes, ctype: str, started: float) -> None:
            self.headers_only(code, len(body), ctype)
            self.wfile.write(body)
            self.log(code, len(body), started)

        def body(self, data: bytes, kbps: int, first_byte_ms: int, cut: int | None, started: float) -> None:
            """The body at kbps (0: at once), stopping after `cut` bytes (None: all of it)."""
            if first_byte_ms:
                time.sleep(first_byte_ms / 1000)
            end = len(data) if cut is None else cut
            sent, piece = 0, 1024 if kbps else len(data) or 1
            t0 = time.monotonic()
            try:
                while sent < end:
                    n = min(piece, end - sent)
                    self.wfile.write(data[sent:sent + n]); sent += n
                    if kbps:
                        ahead = sent / (kbps * 1024) - (time.monotonic() - t0)
                        if ahead > 0:
                            time.sleep(ahead)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            self.log(200, sent, started)

        def do_GET(self):
            started = time.monotonic()
            # "//host/path" is a path here: a client that keeps it has not understood it
            url = urllib.parse.urlsplit("/_double" + self.path if self.path.startswith("//") else self.path)
            path = urllib.parse.unquote(url.path).lstrip("/").replace("\0", "")
            if path == "_knobs":
                query = urllib.parse.parse_qs(url.query, keep_blank_values=True)
                try:
                    knobs.set(query)
                except ValueError as e:
                    return self.plain(400, f"{e}\n".encode(), "text/plain", started)
                return self.plain(200, knobs.text(), "text/plain", started)
            with knobs.lock:
                latency, kbps, first, drop = knobs.latency_ms, knobs.kbps, knobs.first_byte_ms, knobs.drop_rate
                fail = knobs.fail if path.endswith(knobs.only) else ""
            if latency:
                time.sleep(latency / 1000)
            failure = None
            head, _, rest = path.partition("/")
            if head in FAILURES:
                failure, path = head, rest
            elif fail:
                failure = f"_{fail}"
            if failure == "_direct":
                failure = None
            # A redirect may lead to one of the prefixes above
            file = (root / path.removeprefix("_named/")).resolve()
            if root not in file.parents and file != root or not file.is_file():
                return self.plain(404, b"<html><body>404 Not Found</body></html>\n", "text/html", started)
            if failure == "_redirect":
                target = "/" + path if head == "_redirect" else "/_direct/" + path
                if "host" in urllib.parse.parse_qs(url.query):  # //host/path
                    target = f"//{self.headers['Host'].split(':')[0]}:{self.server.server_address[1]}{target}"
                self.send_response(302)
                pad = int(urllib.parse.parse_qs(url.query).get("pad", ["0"])[0])
                query = url.query + "&sig=" + ("a/b+" * pad)[:pad] if pad else url.query
                self.send_header("Location", target + (f"?{query}" if query else ""))
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                return self.log(302, 0, started)
            if failure == "_404":
                return self.plain(404, b"<html><body>404 Not Found</body></html>\n", "text/html", started)
            if failure == "_204":
                self.send_response(204)
                self.send_header("Connection", "close")
                self.end_headers()
                return self.log(204, 0, started)
            if failure == "_500":
                return self.plain(500, b"<html><body>500 Internal Server Error</body></html>\n", "text/html", started)
            if failure == "_html200":
                return self.plain(200, HTML_ERROR, "text/html", started)
            data = file.read_bytes()
            if failure == "_chunked":
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                for i in range(0, len(data), 512):
                    piece = data[i:i + 512]
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                self.wfile.write(b"0\r\n\r\n")
                return self.log(200, len(data), started)
            self.headers_only(200, len(data), "application/octet-stream",
                              size="content-length" if failure == "_lowercase" else "Content-Length",
                              name=urllib.parse.parse_qs(url.query)["name"][0] if failure == "_named" else None)
            if failure == "_stall":
                some = min(len(data) // 2, 512)
                self.wfile.write(data[:some]); self.wfile.flush()
                self.log(200, some, started)
                time.sleep(600)
                return
            cut = None
            if failure in ("_truncated", "_lowercase", "_drop") or (drop and random.random() < drop):
                cut = len(data) // 2
            self.body(data, 4 if failure == "_slow" else kbps, first, cut, started)
            if cut is not None:
                self.close_connection = True

        def log_message(self, fmt, *args):
            pass  # every request is logged by log()

    return Handler


def serve(root: Path, bind: str, port: int, knobs: Knobs, log: Path = LOG,
          echo: bool = True) -> ThreadingHTTPServer:
    """Start the listener in a thread; returns it (port 0 picks a free port)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log, "a")
    handler = make_handler(root.resolve(), knobs, log_file, echo)
    server = ThreadingHTTPServer((bind, port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=REPO / "build" / "content")
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--latency-ms", type=int, default=0)
    ap.add_argument("--kbps", type=int, default=0)
    ap.add_argument("--first-byte-ms", type=int, default=0)
    ap.add_argument("--drop-rate", type=float, default=0.0)
    args = ap.parse_args()
    if not args.root.is_dir():
        sys.exit(f"error: no {args.root}: run tools/dev/make_content.py first")
    knobs = Knobs(args.latency_ms, args.kbps, args.first_byte_ms, args.drop_rate)
    server = serve(args.root, args.bind, args.port, knobs)
    print(f"serving {args.root} on {server.server_address[0]}:{server.server_address[1]}", flush=True)
    print("knobs: " + knobs.text().decode().strip(), flush=True)
    try:
        parent = os.getppid()
        while os.getppid() == parent:  # whoever started it is still there
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
