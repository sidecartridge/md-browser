"""Downloads to the card ("Upload from URL") that work."""
import sys
import unittest
import urllib.parse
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
        # The query is not part of the name, asked for directly or redirected
        for page in ("SMALL.TXT?x=1", "_redirect/SMALL.TXT?x=1", "_redirect/SMALL.TXT?to=http://a/b", "_redirect/SMALL.TXT?host=1"):
            self.assertEqual(self.download(page)["error"], "", page)
            self.assertEqual([p.name for p in self.path.iterdir()], ["SMALL.TXT"])
            (self.path / "SMALL.TXT").unlink()

    def test_long_addresses(self):
        # GitHub sends a release file's request on to one of about 950
        # characters. The page's own request can carry a shorter one.
        for page in ("_redirect/SMALL.TXT?pad=1500", "SMALL.TXT?sig=" + "a/b" * 200):
            self.assertEqual(self.download(page)["error"], "", page[:40])
            self.assertEqual({p.name: p.read_bytes() for p in self.path.iterdir()}, {"SMALL.TXT": FILES["SMALL.TXT"]})
            (self.path / "SMALL.TXT").unlink()
        self.assertNotEqual(self.download("_redirect/SMALL.TXT?pad=2100")["error"], "")
        self.assertEqual(list(self.path.iterdir()), [])

    def test_https(self):
        self.assertEqual(self.download("DISK.ST", base=self.tls["sha256"])["error"], "")
        self.assertEqual((self.path / "DISK.ST").read_bytes(), FILES["DISK.ST"])

    def test_https_sha384_certificate(self):
        # What public authorities now issue: github.com, for one
        self.assertEqual(self.download("SMALL.TXT", base=self.tls["sha384"])["error"], "")
        self.assertEqual((self.path / "SMALL.TXT").read_bytes(), FILES["SMALL.TXT"])

    def test_name_given_by_the_server(self):
        for name, want in (("Their name.ST", "Their name.ST"), ("a/b?.ST", "b_.ST"), (".", "SMALL.TXT")):
            self.assertEqual(self.download("_named/SMALL.TXT?" + urllib.parse.urlencode({"name": name}))["error"], "", name)
            self.assertEqual([p.name for p in self.path.iterdir()], [want])
            (self.path / want).unlink()

    def test_a_name_that_does_not_fit(self):
        # Cut to what fits, both would be the same file
        for end in ("1", "2"):
            self.assertEqual(self.download("n" * 130 + end)["error"], "The name of the file is too long")
        self.assertEqual(list(self.path.iterdir()), [])
        # Only the name it is saved with counts, not the ones on the way
        for page in ("_named/", "_redirect/_named/"):
            self.assertEqual(self.download(page + "n" * 130 + "1?name=OK.ST")["error"], "", page)
            self.assertEqual((self.path / "OK.ST").read_bytes(), b"one")
            (self.path / "OK.ST").unlink()

    def test_a_long_name_with_spaces(self):
        name = "Leisure%20Suit%20Larry%20%281987%29%28Sierra%29%28Disk%201%20of%202%29.st"
        self.assertEqual(self.download(name)["error"], "")
        self.assertEqual({p.name: p.read_bytes() for p in self.path.iterdir()}, {name: b"larry"})

    def test_empty_file(self):
        self.assertEqual(self.download("EMPTY.BIN")["error"], "")
        self.assertEqual((self.path / "EMPTY.BIN").read_bytes(), b"")

    def test_other_files_with_like_names(self):
        for name in ("SMALL.TXT.part", "SMALL.TXT.bak"):
            (self.path / name).write_bytes(b"mine")
        self.assertEqual(self.download("SMALL.TXT")["error"], "")
        self.assertEqual((self.path / "SMALL.TXT.part").read_bytes(), b"mine")
        self.assertEqual(len(list(self.path.iterdir())), 3)

    def test_replaces_a_file(self):
        mine = self.path / "SMALL.TXT"
        mine.write_bytes(b"mine")
        mine.chmod(0o444)
        self.assertEqual(self.download("SMALL.TXT")["error"], "")
        self.assertEqual(mine.read_bytes(), FILES["SMALL.TXT"])
        self.assertEqual(len(list(self.path.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
