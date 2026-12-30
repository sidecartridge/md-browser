"""The file manager's other web calls: inside ST images, moving, attributes,
saving a file to the browser, STX, and cancelling."""
import base64
import os
import socket
import stat
import struct
import sys
import time
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from emu import Device  # noqa: E402
from file_case import FileCase  # noqa: E402


class FileCalls(FileCase):
    def image(self, name="IMG"):
        self.ok(self.dev.get("mkst.cgi", folder=self.folder, name=name, type="720KB", ext="st.rw"))
        return name + ".st.rw"

    def inside(self, image, path="/"):
        items = self.dev.get("img_ls.cgi", folder=self.folder, image=image, path=path)
        return sorted(item["n"] for item in items["items"])

    def test_inside_an_image(self):
        image, data = self.image(), os.urandom(30000)
        (self.path / "FILE.BIN").write_bytes(data)
        self.ok(self.dev.get("img_import_start.cgi", srcFolder=self.folder, src="FILE.BIN",
                             folder=self.folder, image=image, dstPath="/"))
        self.wait("copy_status.cgi")
        self.assertEqual(self.inside(image), ["FILE.BIN"])
        self.ok(self.dev.get("img_ren.cgi", folder=self.folder, image=image, srcPath="/FILE.BIN", dst="NEW.BIN"))
        self.assertEqual(self.inside(image), ["NEW.BIN"])
        (self.path / "OUT").mkdir()
        self.ok(self.dev.get("img_copy_start.cgi", folder=self.folder, image=image, srcPath="/NEW.BIN",
                             dstFolder=self.folder + "/OUT"))
        self.wait("copy_status.cgi")
        self.assertEqual((self.path / "OUT" / "NEW.BIN").read_bytes(), data)
        self.ok(self.dev.get("img_del.cgi", folder=self.folder, image=image, srcPath="/NEW.BIN"))
        self.assertEqual(self.inside(image), [])

    def test_move(self):
        (self.path / "A.ST").write_bytes(b"move me")
        (self.path / "TO").mkdir()
        self.ok(self.dev.get("move_start.cgi", srcFolder=self.folder, src="A.ST", dstFolder=self.folder + "/TO"))
        self.wait("copy_status.cgi")
        self.assertEqual((self.path / "TO" / "A.ST").read_bytes(), b"move me")
        self.assertFalse((self.path / "A.ST").exists())
        self.dev.get("copy_reset.cgi")
        self.assertEqual(self.dev.get("copy_status.cgi")["status"], "idle")

    def test_read_only(self):  # EmuMD's card keeps no hidden mark
        (self.path / "A.ST").write_bytes(b"x")
        for want in (1, 0):
            self.ok(self.dev.get("attr.cgi", folder=self.folder, src="A.ST", hidden=0, readonly=want))
            item = self.dev.get("ls.cgi", folder=self.folder)[0]
            self.assertEqual(item["a"] & 1, want)
            self.assertEqual(bool((self.path / "A.ST").stat().st_mode & stat.S_IWUSR), not want)

    def test_save_to_the_browser(self):
        data = os.urandom(5000)
        (self.path / "A.BIN").write_bytes(data)
        start = self.dev.get("download_start.cgi", token="T9", folder=self.folder, src="A.BIN")
        self.assertEqual(start["fileSize"], len(data))
        got = b""
        for n in range(-(-len(data) // start["chunkSize"])):
            got += base64.b64decode(self.dev.get("download_chunk.cgi", token="T9", chunk=n)["data"])
        self.ok(self.dev.get("download_end.cgi", token="T9"))
        self.assertEqual(got, data)
        self.ok(self.dev.get("download_start.cgi", token="T8", folder=self.folder, src="A.BIN"))
        self.ok(self.dev.get("download_cancel.cgi", token="T8"))
        self.assertTrue(self.dev.get("download_chunk.cgi", token="T8", chunk=0)["error"])

    def stx(self):
        """A Pasti image of standard tracks: 80, two sides, 9 sectors."""
        disk = os.urandom(80 * 2 * 9 * 512)
        out = b"RSY\0" + struct.pack("<HHHBB4x", 3, 1, 0, 160, 2)
        for track in range(160):
            body = disk[track * 4608:(track + 1) * 4608]
            out += struct.pack("<IIHHHBB", 16 + len(body), 0, 9, 0, 6250, track // 2 | (track % 2) << 7, 0) + body
        (self.path / "GAME.STX").write_bytes(out)
        return disk

    def test_stx(self):
        disk = self.stx()
        look = self.dev.get("stx_preflight.cgi", folder=self.folder, name="GAME.STX")
        self.assertIn("lossless", str(look))
        self.ok(self.dev.get("stx_convert_start.cgi", folder=self.folder, name="GAME.STX"))
        self.wait("stx_convert_status.cgi")
        self.assertEqual((self.path / "GAME.st").read_bytes(), disk)

    def test_cancelled_jobs_leave_nothing_half_done(self):
        big = os.urandom(1 << 20) * 24
        (self.path / "BIG.BIN").write_bytes(big)
        (self.path / "TO").mkdir()
        with zipfile.ZipFile(self.path / "BIG.ZIP", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(self.path / "BIG.BIN", "IN.BIN")
        self.stx()
        for start, query, cancel, status, made in (
                ("copy_start.cgi", dict(srcFolder=self.folder, src="BIG.BIN", dstFolder=self.folder + "/TO"),
                 "copy_cancel.cgi", "copy_status.cgi", self.path / "TO" / "BIG.BIN"),
                ("unzip_start.cgi", dict(folder=self.folder, name="BIG.ZIP", dest=self.folder + "/TO"),
                 "unzip_cancel.cgi", "unzip_status.cgi", self.path / "TO" / "IN.BIN"),
                ("stx_convert_start.cgi", dict(folder=self.folder, name="GAME.STX"),
                 "stx_convert_cancel.cgi", "stx_convert_status.cgi", self.path / "GAME.st")):
            self.ok(self.dev.get(start, **query))
            self.dev.get(cancel)
            end = self.wait(status, want=("cancelled", "completed"))
            # A small job can finish before it hears: then it must be whole
            self.assertEqual(made.exists(), end == "completed", start)

    def test_answers_end(self):
        # As browsers ask. No answer says its length: it ends when the server
        # closes, and a page is blank until its scripts have ended
        for name in ("browser_home.shtml", "store.js", "contribute.js", "styles.css", "favicon.png", "folder.cgi?folder=/"):
            with socket.create_connection(("127.0.0.1", self.dev.port), timeout=30) as s:
                s.sendall(f"GET /{name} HTTP/1.1\r\nHost: x\r\nConnection: keep-alive\r\n\r\n".encode())
                start = time.monotonic()
                while s.recv(65536):
                    pass
            self.assertLess(time.monotonic() - start, 1, name)

    def test_return_to_booster(self):
        with Device(name="booster") as dev:  # its own: it does not come back
            self.assertEqual(dev.get("booster.cgi")["status"], "returning_to_booster")
            for _ in range(100):
                if "Jumping to the booster app" in dev.log():
                    return
                time.sleep(0.1)
            self.fail(dev.log()[-1000:])


if __name__ == "__main__":
    unittest.main()
