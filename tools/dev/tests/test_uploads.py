"""Uploads that go wrong: the file that was there stays, and nothing of the new
one does."""
import contextlib
import socket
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
        self.assertIn(b"microSD", self.chunk("F1", (3 << 20) // CHUNK))
        self.assertIn("microSD", self.dev.get("upload_end.cgi", token="F1", size=9)["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_not_all_arrived(self):
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("S1"))
        self.chunk("S1")
        self.assertIn("arrived", self.dev.get("upload_end.cgi", token="S1", size=CHUNK + 1)["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_new_file_lost_at_the_end(self):
        # The old one, already set aside, gets its name back
        (self.path / "A.BIN").write_bytes(b"mine")
        self.ok(self.start("L1"))
        self.chunk("L1")
        (self.path / "A.BIN.uploading").unlink()
        self.assertTrue(self.dev.get("upload_end.cgi", token="L1")["error"])
        self.assertEqual(self.files(), {"A.BIN": b"mine"})

    def test_what_a_power_cut_left_is_kept(self):
        for name, data in (("A.BIN.old", b"older"), ("A.BIN", b"mine"), ("A.BIN.uploading", b"cut")):
            (self.path / name).write_bytes(data)
        self.ok(self.start("O1"))
        self.chunk("O1")
        self.assertIn(".old", self.dev.get("upload_end.cgi", token="O1")["error"])
        self.assertEqual(self.files(), {"A.BIN.old": b"older", "A.BIN": b"mine"})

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
        self.assertIn(b"started again", self.chunk("B1", 2))  # with an answer, not a closed connection
        self.chunk("B2", 0, b"new")
        self.ok(self.dev.get("upload_end.cgi", token="B2", size=3))
        self.assertEqual(self.files(), {"A.BIN": b"new"})

        # The name in another case is the same file on the card
        self.ok(self.start("B3", "a.bin"))
        self.assertTrue(self.start("B4", "A.BIN").get("status"))
        self.assertTrue(self.dev.get("upload_end.cgi", token="B3")["error"])
        self.ok(self.dev.get("upload_cancel.cgi", token="B4"))

    def half_a_piece(self, token, n=0):
        lost = socket.create_connection(("127.0.0.1", self.dev.port), timeout=10)
        self.addCleanup(lost.close)
        lost.sendall(f"POST /upload_chunk.cgi?token={token}&chunk={n} HTTP/1.1\r\nHost: x\r\nContent-Length: 8192\r\n\r\n".encode()
                     + b"o" * 3000)
        time.sleep(0.2)
        return lost

    def test_piece_still_arriving(self):
        # Its upload is cancelled, and another file takes the place
        self.ok(self.start("H1", "OLD.BIN"))
        late = self.half_a_piece("H1")
        self.ok(self.dev.get("upload_cancel.cgi", token="H1"))
        self.ok(self.start("H2"))
        late.sendall(b"o" * 5192)
        with contextlib.suppress(OSError):
            self.assertNotIn(b"chunk_ok", late.recv(4096))
        self.chunk("H2", 0, b"new")
        self.ok(self.dev.get("upload_end.cgi", token="H2", size=3))
        self.assertEqual(self.files(), {"A.BIN": b"new"})

    def test_refused_when_all_has_arrived(self):
        # Before that, the rest of the piece meets a closed connection, and a browser loses the answer
        self.ok(self.start("E1"))
        for token, n, says in (("NOBODY", 0, b"started again"), ("E1", (3 << 20) // CHUNK, b"microSD")):
            piece = self.half_a_piece(token, n)
            piece.settimeout(1)
            with self.assertRaises(TimeoutError, msg=token):
                piece.recv(4096)
            piece.sendall(b"o" * 5192)
            piece.settimeout(10)
            self.assertIn(says, piece.recv(4096))
        self.ok(self.dev.get("upload_cancel.cgi", token="E1"))
        self.assertEqual(self.files(), {})

    def test_lost_connections(self):
        # As many as there are places, each silent half way through a piece
        self.ok(self.start("X1"))
        for _ in range(4):
            self.half_a_piece("X1")
        self.assertIn(b"chunk_ok", self.chunk("X1", 0, b"new"))
        self.ok(self.dev.get("upload_end.cgi", token="X1", size=3000))

    def test_slow_network(self):
        # A piece that stops for a while, as Wi-Fi does, is not a lost one
        self.ok(self.start("W1"))
        slow = self.half_a_piece("W1")
        # EmuMD keeps to the clock only while its network is busy: with nothing
        # else going on, the board's 20 seconds would pass in three
        end = time.monotonic() + 4
        while time.monotonic() < end:
            self.names()
            time.sleep(0.2)
        slow.sendall(b"o" * 5192)
        self.assertIn(b"chunk_ok", slow.recv(4096))
        self.ok(self.dev.get("upload_end.cgi", token="W1", size=8192))
        self.assertEqual(self.files(), {"A.BIN": b"o" * 8192})

    def test_names_too_long(self):
        # Cut short, both would be the same file
        for name in ("n" * 140 + "1.ST", "n" * 140 + "2.ST"):
            self.assertIn("too long", self.start("T1", name)["error"])
        self.ok(self.start("T1", "n" * 127))
        self.ok(self.dev.get("upload_cancel.cgi", token="T1"))
        self.assertEqual(self.files(), {})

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
