"""Uploads that go wrong: the file that was there stays, and nothing of the new
one does."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from file_case import CHUNK, FileCase  # noqa: E402


class Uploads(FileCase):
    device = {"file_limit": 3 << 20}

    def start(self, token, name="A.BIN"):
        return self.dev.get("upload_start.cgi", token=token, folder=self.folder, src=name)

    def chunk(self, token, n=0, data=b"x" * CHUNK):
        try:
            return self.dev.raw("upload_chunk.cgi", data=data, token=token, chunk=n)
        except OSError:  # not an upload it knows; a crash is another error
            return b""

    def files(self):
        return {p.name: p.read_bytes() for p in self.path.iterdir()}

    def test_replaces_only_when_complete(self):
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("R1"))
        self.chunk("R1")
        self.assertEqual(self.files()["A.BIN"], b"mine")
        self.ok(self.dev.get("upload_end.cgi", token="R1", size=CHUNK))
        self.assertEqual(self.files(), {"A.BIN": b"x" * CHUNK})

    def test_cancelled(self):
        (self.path / "A.BIN").write_bytes(b"mine")
        for name in ("A.BIN", "NEW.BIN"):
            self.ok(self.start("C1", name))
            self.chunk("C1")
            self.ok(self.dev.get("upload_cancel.cgi", token="C1"))
            self.assertEqual(self.files(), {"A.BIN": b"mine"})
            self.assertTrue(self.dev.get("upload_end.cgi", token="C1")["error"])

    def test_card_full(self):
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("F1"))
        self.assertIn(b"error", self.chunk("F1", (3 << 20) // CHUNK))
        self.assertIn("written", self.dev.get("upload_end.cgi", token="F1")["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_not_all_arrived(self):
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("S1"))
        self.chunk("S1")
        self.assertTrue(self.dev.get("upload_end.cgi", token="S1", size=CHUNK + 1)["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_new_file_lost_at_the_end(self):
        # The old one, already set aside, gets its name back
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("L1"))
        self.chunk("L1")
        (self.path / "A.BIN.uploading").unlink()
        self.assertTrue(self.dev.get("upload_end.cgi", token="L1")["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_names_that_are_taken(self):
        (self.path / "DIR").mkdir()
        self.assertIn("folder", self.start("N1", "DIR")["error"])
        (self.path / "RO.BIN").write_bytes(b"mine")
        (self.path / "RO.BIN").chmod(0o444)
        self.assertIn("read-only", self.start("N2", "RO.BIN")["error"])
        self.assertEqual((self.path / "RO.BIN").read_bytes(), b"mine")
        self.assertEqual(sorted(p.name for p in self.path.iterdir()), ["DIR", "RO.BIN"])

    def test_started_again(self):
        # The page was reloaded: the first upload ends, whatever still arrives
        self.ok(self.start("B1"))
        self.chunk("B1")
        self.ok(self.start("B2"))
        self.assertNotIn(b"chunk_ok", self.chunk("B1", 1, b"old" * 100))
        self.chunk("B2", 0, b"new")
        self.ok(self.dev.get("upload_end.cgi", token="B2", size=3))
        self.assertEqual(self.files(), {"A.BIN": b"new"})

    def test_forgotten(self):
        # Four places, each kept by a page that was closed
        for n in range(4):
            self.ok(self.start(f"P{n}", f"{n}.BIN"))
        self.assertTrue(self.start("P4", "4.BIN")["error"])
        time.sleep(2.5)  # UPLOAD_IDLE_MS in mdfw.ini, and a little more
        self.ok(self.start("P4", "4.BIN"))
        self.assertEqual(list(self.files()), ["4.BIN.uploading"])
        self.ok(self.dev.get("upload_cancel.cgi", token="P4"))


if __name__ == "__main__":
    unittest.main()
