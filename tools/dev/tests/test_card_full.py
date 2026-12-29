"""A card that fills up during a download, and the download after it."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from download_case import FILES, DownloadCase  # noqa: E402


class CardFull(DownloadCase):
    device = {"file_limit": 3 << 20}

    def test_card_full_then_another(self):
        (self.dev.dir / "www" / "BIG.ST").write_bytes(bytes(5 << 20))
        (self.path / "BIG.ST").write_bytes(b"mine")
        self.assertIn("microSD", self.download("BIG.ST", limit=60)["error"])
        self.assertEqual([p.read_bytes() for p in self.path.iterdir()], [b"mine"])
        # At once, while the first server still has more to send
        self.assertEqual(self.download("DISK.ST")["error"], "")
        time.sleep(18)  # past the time lwIP gives a silent connection
        self.assertEqual((self.path / "DISK.ST").read_bytes(), FILES["DISK.ST"])
        self.assertEqual(self.dev.get("download_status.cgi")["error"], "")
        self.assertEqual(len(list(self.path.iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
