"""Downloads from the public storage, checked against what it lists."""
import struct
import sys

import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import content_server  # noqa: E402
import emu  # noqa: E402
import make_content  # noqa: E402


class Store(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = emu.ROOT / "build" / "content"
        make_content.build(root)
        cls.server = content_server.serve(root, "127.0.0.1", 0, content_server.Knobs(), echo=False)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.port = cls.server.server_address[1]
        cls.dev = emu.Device(name="store", settings={"HOST": f"http://{emu.HOST_SEEN_BY_DEVICE}:{cls.port}/v2"}).start()
        cls.addClassCleanup(cls.dev.stop)
        # A set of several disks, as the pages will read it
        cls.disk = root / "v2" / "console" / "DISK"
        cls.set = next(p for p in sorted(cls.disk.glob("*/*.SET")) if p.read_bytes()[6] == 3)
        data = cls.set.read_bytes()
        cls.disks = [(f"/console/DISK/{cls.set.parent.name}/{cls.set.stem}.D{n + 1:02d}",
                      *struct.unpack_from("<II", data, 16 + 32 * n)) for n in range(3)]

    def setUp(self):
        self.fail_with("")
        self.name = self._testMethodName.upper()[5:]
        self.path = self.dev.sd / self.name
        self.path.mkdir()

    def fail_with(self, how):
        urllib.request.urlopen(f"http://127.0.0.1:{self.port}/_knobs?fail={how}").close()

    def ask(self, disk=0, **changes):
        path, size, crc = self.disks[disk]
        query = dict(folder="/" + self.name, path=path, name=f"Disk {disk + 1}.st.rw", size=size, crc=f"{crc:08X}")
        query.update(changes)
        return self.dev.get("store_get.cgi", **{k: v for k, v in query.items() if v is not None})

    def files(self):
        return {p.name: p.read_bytes() for p in self.path.iterdir()}

    def test_a_set_of_disks(self):
        for n in range(3):
            answer = self.ask(n)
            self.assertEqual(answer["error"], "")
            end = self.dev.wait_download()
            self.assertEqual((end["error"], end["done"], end["received"]), ("", answer["id"], self.disks[n][1]))
        want = {f"Disk {n + 1}.st.rw": Path(f"{self.set.with_suffix('')}.D{n + 1:02d}").read_bytes() for n in range(3)}
        self.assertEqual(self.files(), want)

    def test_damaged_or_changed(self):
        for change in ({"crc": "00000001"}, {"size": self.disks[0][1] + 512}):
            answer = self.ask(**change)
            self.assertEqual(answer["error"], "")
            end = self.dev.wait_download()
            self.assertIn("did not arrive as listed", end["error"])
            self.assertNotEqual(end["done"], answer["id"])
            self.assertEqual(self.files(), {})

    def test_server_failures(self):
        # A login page of a public Wi-Fi arrives as 200, and a chunked answer has no size
        for how, message in (("html200", "as listed"), ("truncated", "too soon"), ("404", "404")):
            self.fail_with(how)
            self.ask()
            self.assertIn(message, self.dev.wait_download()["error"], how)
            self.assertEqual(self.files(), {}, how)

    def test_answer_without_a_size(self):
        self.fail_with("chunked")
        self.ask()
        self.assertNotEqual(self.dev.wait_download()["error"], "")
        self.assertEqual(self.files(), {})

    def test_existing_file(self):
        mine = self.path / "Disk 1.st.rw"
        mine.write_bytes(b"my saved game")
        for name in ("Disk 1.st.rw", "DISK 1.ST.RW"):
            answer = self.ask(name=name)
            self.assertTrue(answer["exists"])
            self.assertEqual(mine.read_bytes(), b"my saved game")
        self.ask(replace=1)
        self.assertEqual(self.dev.wait_download()["error"], "")
        self.assertEqual(len(mine.read_bytes()), self.disks[0][1])
        self.assertEqual(len(self.files()), 1)

    def test_folder_with_that_name(self):
        folder = self.path / "Disk 1.st.rw"
        folder.mkdir()
        for replace in (None, 1):
            answer = self.ask(replace=replace)
            self.assertIn("folder", answer["error"])
            self.assertNotIn("exists", answer)
        self.assertEqual([p.name for p in self.path.iterdir()], ["Disk 1.st.rw"])

    def test_upload_from_url_afterwards(self):
        # It has its own name and size, not those of the storage's file
        self.ask()
        self.assertEqual(self.dev.wait_download()["error"], "")
        path, size, _ = self.disks[1]
        url = f"http://{emu.HOST_SEEN_BY_DEVICE}:{self.port}/v2{path}"
        self.assertEqual(self.dev.get("download.cgi", folder="/" + self.name, url=url)["error"], "")
        self.assertEqual(self.dev.wait_download()["error"], "")
        self.assertEqual({n: len(d) for n, d in self.files().items()},
                         {"Disk 1.st.rw": self.disks[0][1], Path(path).name: size})

    def test_file_that_appears_meanwhile(self):
        self.ask()
        (self.path / "Disk 1.st.rw").write_bytes(b"mine")
        self.assertIn("exists", self.dev.wait_download()["error"])
        self.assertEqual(self.files(), {"Disk 1.st.rw": b"mine"})

    def test_bad_requests(self):
        before = self.dev.get("download_status.cgi")["id"]
        for change in ({"name": "../x.st"}, {"name": "a/b.st"}, {"name": "a..b.st"}, {"name": "a:b.st"}, {"name": "a?.st"}, {"name": ""},
                       {"name": " a.st"}, {"name": "a.st."}, {"name": "a\nb.st"}, {"name": "x" * 128}, {"name": None},
                       {"path": "/../x"}, {"path": "console/x"}, {"path": "/x?y=1"}, {"path": "/" + "x" * 250},
                       {"path": "@evil.example/x"}, {"path": None}, {"size": 0}, {"size": "512abc"}, {"size": -1}, {"size": None}, {"crc": "12"},
                       {"crc": "GGGGGGGG"}, {"crc": None}, {"folder": "/.."}, {"folder": None}, {"folder": "/" + "f" * 254}):
            self.assertTrue(self.ask(**change).get("error"), change)
        self.assertEqual(self.dev.get("download_status.cgi")["id"], before)
        self.assertEqual(self.files(), {})

    def test_one_at_a_time(self):
        self.assertEqual(self.ask(0)["error"], "")
        self.assertIn("already in progress", self.ask(1)["error"])
        self.assertEqual(self.dev.wait_download()["error"], "")
        self.assertEqual(list(self.files()), ["Disk 1.st.rw"])


if __name__ == "__main__":
    unittest.main()
