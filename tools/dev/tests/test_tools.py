"""The bench's own tools: the made-up storage and the stand-in server."""
import struct
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import content_server  # noqa: E402
import make_content  # noqa: E402


class Content(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.counts = make_content.build(cls.root)
        cls.console = cls.root / "v2" / "console"

    def read(self, path, size=None, check=None):
        data = (self.console / path).read_bytes()
        if size is not None:
            self.assertEqual(len(data), size, path)
        if check is not None:
            self.assertEqual(zlib.crc32(data), check, path)
        return data

    def test_every_size_and_checksum_agrees(self):
        catalog, games, sets = self.read("CATALOG.BIN", 384), 0, set()
        self.assertEqual(struct.unpack_from("<4sHH", catalog), (b"MDCC", 5, 27))
        for i, letter in enumerate(make_content.LETTERS):
            count, record, size, check = struct.unpack_from("<HHII", catalog, 16 + 12 * i)
            index = self.read(f"INDEX/{letter}.IDX", size, check)
            self.assertEqual((record, size), (128, 16 + 128 * count))
            games += count
            for r in (index[16 + 128 * n:144 + 128 * n] for n in range(count)):
                gid, sid = struct.unpack_from("<I", r)[0], struct.unpack_from("<I", r, 100)[0]
                pic, _, _, txt, _, set_check = struct.unpack_from("<6I", r, 104)
                if r[91] & 8:
                    self.read(f"GAME/{gid >> 24:02X}/{gid:08X}.PIC", 32048, pic)
                if r[91] & 192:
                    self.read(f"GAME/{gid >> 24:02X}/{gid:08X}.TXT", 358, txt)
                disks = self.read(f"DISK/{sid >> 24:02X}/{sid:08X}.SET", None, set_check)
                self.assertEqual(disks[6], r[90])
                if sid not in sets:
                    for n in range(disks[6]):
                        size, check = struct.unpack_from("<II", disks, 16 + 32 * n)
                        self.read(f"DISK/{sid >> 24:02X}/{sid:08X}.D{n + 1:02d}", size, check)
                sets.add(sid)
        self.assertEqual((games, len(sets)), self.counts)

    def test_server_lets_pages_read_it(self):
        server = content_server.serve(self.root, "127.0.0.1", 0, content_server.Knobs(),
                                      log=self.root / "log", echo=False)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}/"
        asked = urllib.request.Request(base + "v2/console/CATALOG.BIN", headers={"Origin": "http://page.test"})
        with urllib.request.urlopen(asked) as answer:
            self.assertEqual(answer.headers["Access-Control-Allow-Origin"], "*")
            self.assertEqual(answer.read(), self.read("CATALOG.BIN"))
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "../" * 12 + "etc/hosts")
        self.assertEqual(err.exception.code, 404)
        err.exception.close()


if __name__ == "__main__":
    unittest.main()
