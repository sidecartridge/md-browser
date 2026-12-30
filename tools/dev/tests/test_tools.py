"""The bench's own tools: the made-up storage and the stand-in server."""
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEV))
import console  # noqa: E402
import content_server  # noqa: E402
import make_content  # noqa: E402
import swd  # noqa: E402


class Board(unittest.TestCase):
    def test_the_console_hides_the_network_and_its_password(self):
        lines = ["WIFI_PASSWORD (STR): pa ss,w0rd", "WIFI_SSID (STR): My, house", "The password is: pa ss,w0rd",
                 "Connecting to SSID=My, house, password=pa ss,w0rd, auth=00400004. ASYNC", "again pa ss,w0rd in My, house"]
        c = console.Console()
        text = "\n".join(c.clean(line) for line in lines)
        self.assertNotIn("w0rd", text)
        self.assertNotIn("house", text)
        self.assertIn("auth=00400004", text)
        # The first line that a capture sees may be any of them
        for line in lines[:4]:
            shown = console.Console().clean(line)
            self.assertFalse("w0rd" in shown or "house" in shown, shown)
        self.assertEqual(console.Console().clean("The password is: <null>"), "The password is: <null>")
        # A capture that starts in the middle of a line has lost what its value is
        c = console.Console()
        self.assertEqual(c.lines(b"SWORD (STR): pa ss,w"), [])
        self.assertEqual(c.lines(b"0rd\r\nmain\r\nWIFI_SSID (STR): My, ho"), ["main"])
        self.assertEqual(c.lines(b"use\r\n"), ["WIFI_SSID (STR): <hidden>"])

    def test_only_the_apps_flash_is_written(self):
        def elf(*segments):
            head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<2H5I6H", 2, 40, 1, 0, 52, 0, 0, 52, 32, len(segments), 0, 0, 0)
            return head + b"".join(struct.pack("<8I", 1, 0, 0x20000000, at, size, size, 5, 4096) for at, size in segments) + bytes(1 << 20)
        with tempfile.NamedTemporaryFile() as f:
            for segments, outside in ((((0x10000000, 0xDAE38), (0x20040000, 0)), 0), (((0x10000000, 256), (0x10120000, 256)), 1),
                                      (((0x1011FF00, 512),), 1), (((0x101FF000, 4096),), 1)):
                f.seek(0)
                f.truncate()
                f.write(elf(*segments))
                f.flush()
                self.assertEqual(len(swd.outside_app(f.name)), outside, segments)
            f.truncate(200)
            with self.assertRaises(swd.SwdError):
                swd.outside_app(f.name)

    def test_flash_refuses_what_it_does_not_know(self):
        for args in ([], ["debg"], ["debug", "--buildonly"]):
            self.assertEqual(subprocess.run([str(DEV / "flash.sh"), *args], capture_output=True).returncode, 2, args)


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
