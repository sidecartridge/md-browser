"""Downloads that fail: said so, and nothing on the card is lost."""
import sys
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
