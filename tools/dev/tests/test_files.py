"""The file manager's web calls, against the emulated device."""
import io
import os
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from file_case import CHUNK, FileCase  # noqa: E402

class Files(FileCase):
    def test_list(self):
        (self.path / "GAME.ST").write_bytes(b"x" * 100)
        (self.path / "Long name (1).st.rw").write_bytes(b"")
        (self.path / "SUB").mkdir()
        self.assertEqual(self.names(), ["GAME.ST", "Long name (1).st.rw", "SUB"])
        self.assertEqual(self.dev.get("folder.cgi", folder=self.folder), ["SUB"])

    def test_deep_folders_with_many_files(self):
        deep, want = self.path, [f"A file with a long name, number {n:03d}.ST" for n in range(150)]
        for level in range(8):
            deep = deep / f"LEVEL{level}"
            deep.mkdir()
            for name in want:
                (deep / name).touch()
            folder = "/" + str(deep.relative_to(self.dev.sd))
            got, answer = [], [{}]
            while answer and answer[-1] == {}:  # an empty last item: there is more
                answer = self.dev.get("ls.cgi", folder=folder, nextItem=len(got))
                got += [item["n"] for item in answer if item]
            self.assertEqual(sorted(got), want)

    def test_folder_rename_delete(self):
        self.ok(self.dev.get("mkdir.cgi", folder=self.folder, src="NEW"))
        self.assertTrue((self.path / "NEW").is_dir())
        (self.path / "A.TXT").write_text("a")
        self.ok(self.dev.get("ren.cgi", folder=self.folder, src="A.TXT", dst="B.TXT"))
        self.assertEqual(self.names(), ["B.TXT", "NEW"])
        self.ok(self.dev.get("del.cgi", folder=self.folder, src="B.TXT"))
        self.assertEqual(self.names(), ["NEW"])

    def test_upload(self):
        data = os.urandom(40 * CHUNK + 777)
        self.upload("UP.BIN", data)
        self.assertEqual((self.path / "UP.BIN").read_bytes(), data)

    def test_blank_image(self):
        self.ok(self.dev.get("mkst.cgi", folder=self.folder, name="BLANK", type="720KB", label="GAMES", ext="st"))
        image = (self.path / "BLANK.st").read_bytes()
        self.assertEqual(len(image), 80 * 2 * 9 * 512)
        self.assertNotIn(b"error", self.dev.raw("img_ls.cgi", folder=self.folder, image="BLANK.st"))

    def test_convert_there_and_back(self):
        disk = os.urandom(3000) + bytes(80 * 2 * 9 * 512 - 3000)
        disk = disk[:24] + bytes([9, 0, 2, 0]) + disk[28:]
        (self.path / "A.ST").write_bytes(disk)
        self.ok(self.dev.get("floppy_convert.cgi", folder=self.folder, src="A.ST"))
        (self.path / "A.ST").unlink()
        msa = next(p for p in self.path.iterdir() if p.suffix.lower() == ".msa")
        self.assertLess(msa.stat().st_size, 20000)
        self.ok(self.dev.get("floppy_convert.cgi", folder=self.folder, src=msa.name))
        back = next(p for p in self.path.iterdir() if p.suffix.lower() == ".st")
        self.assertEqual(back.read_bytes(), disk)

    def test_images_in_the_root_folder(self):
        self.ok(self.dev.get("mkst.cgi", folder="/", name="ROOT", type="720KB", label="GAMES", ext="st"))
        disk = (self.dev.sd / "ROOT.st").read_bytes()
        self.assertEqual(len(disk), 80 * 2 * 9 * 512)
        self.ok(self.dev.get("floppy_convert.cgi", folder="/", src="ROOT.st"))
        (self.dev.sd / "ROOT.st").unlink()
        msa = next(p for p in self.dev.sd.iterdir() if p.suffix.lower() == ".msa")
        self.ok(self.dev.get("floppy_convert.cgi", folder="/", src=msa.name))
        back = next(p for p in self.dev.sd.iterdir() if p.suffix.lower() == ".st")
        self.assertEqual(back.read_bytes(), disk)

    def test_unzip(self):
        inside = os.urandom(50000)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("DIR/ONE.BIN", inside)
            z.writestr("TWO.TXT", "two" * 1000)
        (self.path / "A.ZIP").write_bytes(buf.getvalue())
        self.ok(self.dev.get("unzip_start.cgi", folder=self.folder, name="A.ZIP", dest=self.folder))
        self.wait("unzip_status.cgi")
        self.assertEqual((self.path / "DIR" / "ONE.BIN").read_bytes(), inside)
        self.assertEqual((self.path / "TWO.TXT").read_text(), "two" * 1000)

    def test_copy(self):
        data = os.urandom(200000)
        (self.path / "A.ST").write_bytes(data)
        (self.path / "TO").mkdir()
        self.ok(self.dev.get("copy_start.cgi", srcFolder=self.folder, src="A.ST", dstFolder=self.folder + "/TO"))
        self.wait("copy_status.cgi")
        self.assertEqual((self.path / "TO" / "A.ST").read_bytes(), data)

    def test_outside_the_card(self):
        # Seen in the firmware's own words: EmuMD's card has a guard of its own
        for folder in ("/../..", f"/{self.name}/../..", f"/{self.name}/a..b"):
            before = len(self.dev.log())
            self.assertEqual(self.dev.get("ls.cgi", folder=folder), [])
            self.assertIn("Invalid folder parameter", self.dev.log()[before:], folder)
        self.assertTrue(self.dev.get("mkdir.cgi", folder=self.folder, src="../OUT")["error"])
        self.assertEqual(self.names(), [])


if __name__ == "__main__":
    unittest.main()
