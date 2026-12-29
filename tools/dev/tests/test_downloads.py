"""Downloads to the card ("Upload from URL") that work."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from download_case import FILES, DownloadCase  # noqa: E402


class Downloads(DownloadCase):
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

    def test_replaces_a_file(self):
        mine = self.path / "SMALL.TXT"
        mine.write_bytes(b"mine")
        mine.chmod(0o444)
        self.assertEqual(self.download("SMALL.TXT")["error"], "")
        self.assertEqual(mine.read_bytes(), FILES["SMALL.TXT"])
        self.assertEqual(len(list(self.path.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
