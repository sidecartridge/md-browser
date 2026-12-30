"""What the download suites share: an emulated device, and a local server that
can be slow or fail, over HTTP and HTTPS."""
import ssl
import subprocess
import threading
import unittest

import content_server
import emu

FILES = {"DISK.ST": bytes(range(256)) * 3280, "SMALL.TXT": b"hello\n", "EMPTY.BIN": b"",
         "n" * 130 + "1": b"one", "n" * 130 + "2": b"two",
         "Leisure Suit Larry (1987)(Sierra)(Disk 1 of 2).st": b"larry"}


class DownloadCase(unittest.TestCase):
    device = {}  # options of emu.Device

    @classmethod
    def setUpClass(cls):
        cls.dev = emu.Device(name=cls.__name__.lower(), **cls.device).start()
        cls.addClassCleanup(cls.dev.stop)
        www = cls.dev.dir / "www"
        www.mkdir()
        for name, data in FILES.items():
            (www / name).write_bytes(data)
        cls.server = content_server.serve(www, "127.0.0.1", 0, content_server.Knobs(),
                                          log=cls.dev.dir / "server.log", echo=False)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.base = f"http://{emu.HOST_SEEN_BY_DEVICE}:{cls.server.server_address[1]}/"

        cls.tls = {}
        for name, key in (("sha256", ["-newkey", "rsa:2048", "-sha256"]),
                          ("sha384", ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:secp384r1", "-sha384"])):
            pem = cls.dev.dir / f"{name}.pem"
            subprocess.run(["openssl", "req", "-x509", *key, "-nodes", "-days", "30", "-subj", "/CN=bench",
                            "-keyout", pem, "-out", f"{pem}.crt"], check=True, capture_output=True)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(f"{pem}.crt", pem)
            server = content_server.ThreadingHTTPServer(("127.0.0.1", 0), cls.server.RequestHandlerClass)
            server.daemon_threads = True
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.addClassCleanup(server.server_close)
            cls.addClassCleanup(server.shutdown)
            cls.tls[name] = f"https://{emu.HOST_SEEN_BY_DEVICE}:{server.server_address[1]}/"

    def setUp(self):
        self.name = self._testMethodName.upper()[5:]
        self.path = self.dev.sd / self.name
        self.path.mkdir()

    def download(self, url, limit=30, base=None):
        answer = self.dev.get("download.cgi", folder="/" + self.name, url=(base or self.base) + url)
        self.assertEqual(answer["error"], "")
        return self.dev.wait_download(limit)
