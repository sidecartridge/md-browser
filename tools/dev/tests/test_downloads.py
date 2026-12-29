"""Downloads to the card ("Upload from URL"), against the emulated device and
a local server that can be slow or fail."""
import sys
import unittest
import urllib.request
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

    def setUp(self):
        self.name = self._testMethodName.upper()[5:]
        self.path = self.dev.sd / self.name
        self.path.mkdir()

    def download(self, url, limit=30):
        answer = self.dev.get("download.cgi", folder="/" + self.name, url=self.base + url)
        self.assertEqual(answer["error"], "")
        return self.dev.wait_download(limit)

    def test_whole_disk(self):
        self.assertEqual(self.download("DISK.ST")["error"], "")
        self.assertEqual((self.path / "DISK.ST").read_bytes(), FILES["DISK.ST"])

    def test_small_file(self):
        self.download("SMALL.TXT")
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), FILES["SMALL.TXT"])

    def test_redirect_and_query(self):
        # The query is not part of the name, asked for directly or redirected
        for page in ("SMALL.TXT?x=1", "_redirect/SMALL.TXT?x=1"):
            self.download(page)
            self.assertEqual([p.name for p in self.path.iterdir()], ["SMALL.TXT"])
            (self.path / "SMALL.TXT").unlink()

    def test_not_found(self):
        self.assertIn("404", self.download("NOPE.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    def test_server_error(self):
        self.assertIn("500", self.download("_500/DISK.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    @unittest.expectedFailure  # today a disk cut in half is reported as downloaded
    def test_cut_short(self):
        self.assertNotEqual(self.download("_truncated/DISK.ST")["error"], "")
        self.assertEqual(list(self.path.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
