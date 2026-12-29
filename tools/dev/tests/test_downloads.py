"""Downloads to the card ("Upload from URL"), against the emulated device and
a local server that can be slow or fail."""
import ssl
import subprocess
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import content_server  # noqa: E402
import emu  # noqa: E402

FILES = {"DISK.ST": bytes(range(256)) * 3280, "SMALL.TXT": b"hello\n", "EMPTY.BIN": b""}


class Downloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = emu.Device(name="downloads").start()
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

    def test_whole_disk(self):
        self.assertEqual(self.download("DISK.ST")["error"], "")
        self.assertEqual((self.path / "DISK.ST").read_bytes(), FILES["DISK.ST"])

    def test_small_file(self):
        self.download("SMALL.TXT")
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), FILES["SMALL.TXT"])

    def test_redirect_and_query(self):
        self.download("_redirect/SMALL.TXT?x=1")
        self.assertEqual([p.name for p in self.path.iterdir()], ["SMALL.TXT"])

    def test_https(self):
        self.assertEqual(self.download("DISK.ST", base=self.tls["sha256"])["error"], "")
        self.assertEqual((self.path / "DISK.ST").read_bytes(), FILES["DISK.ST"])

    def test_https_sha384_certificate(self):
        # What public authorities now issue: github.com, for one
        self.assertEqual(self.download("SMALL.TXT", base=self.tls["sha384"])["error"], "")
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), FILES["SMALL.TXT"])

    def test_not_found(self):
        self.assertIn("404", self.download("NOPE.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    def test_server_error(self):
        self.assertIn("500", self.download("_500/DISK.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    def test_cut_short(self):
        self.assertNotEqual(self.download("_truncated/DISK.ST")["error"], "")
        self.assertEqual(list(self.path.iterdir()), [])

    def test_replaces_a_file(self):
        mine = self.path / "SMALL.TXT"
        mine.write_bytes(b"mine")
        mine.chmod(0o444)
        self.assertEqual(self.download("SMALL.TXT")["error"], "")
        self.assertEqual(mine.read_bytes(), FILES["SMALL.TXT"])
        self.assertEqual(len(list(self.path.iterdir())), 1)

    def test_failure_keeps_the_file_there(self):
        mine = self.path / "DISK.ST"
        for how in ("_404/", "_500/", "_truncated/"):
            mine.write_bytes(b"mine")
            self.assertNotEqual(self.download(how + "DISK.ST")["error"], "", how)
            self.assertEqual((mine.read_bytes(), len(list(self.path.iterdir()))), (b"mine", 1), how)

    def test_what_a_power_cut_left_is_kept(self):
        # Between the two renames: the old file set aside, the new one whole
        for name, data in (("SMALL.TXT.old", b"older"), ("SMALL.TXT", b"mine"), ("SMALL.TXT.part", b"cut")):
            (self.path / name).write_bytes(data)
        self.assertIn(".old", self.download("SMALL.TXT")["error"])
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), b"mine")
        self.assertEqual((self.path / "SMALL.TXT.old").read_bytes(), b"older")


if __name__ == "__main__":
    unittest.main()
