"""Downloads that fail: said so, and nothing on the card is lost."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from download_case import FILES, DownloadCase  # noqa: E402


class DownloadFailures(DownloadCase):
    def test_not_found(self):
        self.assertIn("404", self.download("NOPE.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    def test_server_error(self):
        self.assertIn("500", self.download("_500/DISK.ST")["error"])
        self.assertEqual(list(self.path.iterdir()), [])

    def test_cut_short(self):
        self.assertNotEqual(self.download("_truncated/DISK.ST")["error"], "")
        self.assertEqual(list(self.path.iterdir()), [])

    def test_failure_keeps_the_file_there(self):
        mine = self.path / "DISK.ST"
        for how in ("_404/", "_500/", "_truncated/", "_lowercase/", "_chunked/", "_204/"):
            mine.write_bytes(b"mine")
            self.assertNotEqual(self.download(how + "DISK.ST")["error"], "", how)
            self.assertEqual((mine.read_bytes(), len(list(self.path.iterdir()))), (b"mine", 1), how)

    def test_what_a_power_cut_left_is_kept(self):
        # Between the two renames: the old file set aside, the new one whole
        for name, data in (("SMALL.TXT.old", b"older"), ("SMALL.TXT", b"mine"), ("SMALL.TXT.downloading", b"cut")):
            (self.path / name).write_bytes(data)
        self.assertIn(".old", self.download("SMALL.TXT")["error"])
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), b"mine")
        self.assertEqual((self.path / "SMALL.TXT.old").read_bytes(), b"older")

    def test_new_file_lost_at_the_end(self):
        # The old one, already set aside, gets its name back
        (self.dev.dir / "www" / "SHORT.ST").write_bytes(bytes(12 << 10))
        mine, partial = self.path / "SHORT.ST", self.path / "SHORT.ST.downloading"
        mine.write_bytes(b"mine")
        self.dev.get("download.cgi", folder="/" + self.name, url=self.base + "_slow/SHORT.ST")
        end = time.monotonic() + 20
        while not partial.exists():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.05)
        partial.unlink()
        self.assertNotEqual(self.dev.wait_download()["error"], "")
        self.assertEqual({p.name: p.read_bytes() for p in self.path.iterdir()}, {"SHORT.ST": b"mine"})

    def test_a_folder_with_that_name(self):
        for full in (True, False):
            folder = self.path / "SMALL.TXT"
            folder.mkdir()
            if full:
                (folder / "mine.txt").write_bytes(b"mine")
            for page in ("SMALL.TXT", "_named/DISK.ST?name=SMALL.TXT"):
                self.assertIn("folder", self.download(page)["error"], page)
                self.assertEqual([p.name for p in self.path.iterdir()], ["SMALL.TXT"], page)
                self.assertEqual(len(list(folder.iterdir())), full, page)
            for p in folder.iterdir():
                p.unlink()
            folder.rmdir()

    def test_folder_too_long(self):
        deep = self.path / ("d" * 120) / ("e" * 105)
        deep.mkdir(parents=True)
        folder = "/" + str(deep.relative_to(self.dev.sd))
        self.assertGreater(len(folder), 230)
        self.dev.get("download.cgi", folder=folder, url=self.base + "SMALL.TXT")
        self.assertIn("too long", self.dev.wait_download()["error"])
        self.assertEqual(list(deep.iterdir()), [])

    def test_no_host(self):
        self.assertNotEqual(self.download("X.ST", base="http:///")["error"], "")
        self.assertEqual(list(self.path.iterdir()), [])

    def test_server_that_stops_sending(self):
        (self.path / "DISK.ST").write_bytes(b"mine")
        self.assertNotEqual(self.download("_stall/DISK.ST", limit=50)["error"], "")
        self.assertEqual([p.read_bytes() for p in self.path.iterdir()], [b"mine"])


if __name__ == "__main__":
    unittest.main()
