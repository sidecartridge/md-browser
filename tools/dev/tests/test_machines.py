"""The app on an ST, a TT and a Falcon: its screen, its keys and its pages."""
import re
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import emu  # noqa: E402

BLANK, BLACK = "." * 320, "#" * 320
ESC, SPACE = 0x01, 0x39
MEGASTE_SPEED = 0xFF8E21
VIDEL = 0xFF8266, 0xFF8267, 0xFF8210, 0xFF8211, 0xFF82C3  # colours, line length, doubling
REZ, CONTERM = 0x44C, 0x484  # TOS: the screen mode, and bit 3: the shift keys with every key


def shown(rows, wanted):
    """Whether the picture `wanted` is in `rows`, which can have more lines."""
    return any(rows[y:y + len(wanted)] == wanted for y in range(len(rows) - len(wanted) + 1))


def drawn(rows):
    """The QR screen, on any machine: its title is white on black, at the top."""
    return rows[0].count("#") > 100


def desktop(rows):
    """GEM's menu bar: white, with a black line below it."""
    return rows[0] == BLANK and BLACK in rows[8:14]


def byte(dev, address):
    answer = dev.debugger(f"m ${address:x}-${address + 1:x}")
    return int(re.search(rf"(?i)^{address:08X}: ([0-9a-f]{{2}})", answer, re.M)[1], 16)


def port_a(dev):
    """Register 14 of the sound chip."""
    return int(re.search(r"Reg \$0E : \$([0-9A-F]{2})", dev.debugger("info ym"))[1], 16)


class Machines(unittest.TestCase):
    def wait(self, dev, right, limit):
        end = time.monotonic() + limit
        while not right(rows := dev.screen()):
            self.assertTrue(dev.alive(), "the firmware stopped")
            self.assertLess(time.monotonic(), end, "\n" + "\n".join(rows))
            time.sleep(0.5)
        return rows

    def check_way_out(self, machine, limit, mode=0):
        """A key goes on to the desktop, with the computer as its TOS had it: its
        own screen `mode`, the keyboard's setting and a TT's speaker."""
        videl = [f"m ${at:x}-${at + 1:x}" for at in VIDEL] if machine.startswith("falcon") else []
        with emu.Device(name=machine, machine=machine, at_start=videl) as dev:
            (dev.sd / "GAMES").mkdir()
            self.assertIn("GAMES", str(dev.get("ls.cgi", folder="/")))
            self.assertIn(b"</html>", dev.raw("browser_home.shtml"))
            self.wait(dev, drawn, limit)
            self.assertEqual(byte(dev, REZ), 0)
            self.assertTrue(byte(dev, CONTERM) & 8)
            if machine == "tt":
                self.assertTrue(port_a(dev) & 0x40, "the speaker is on")
            dev.press(SPACE)
            end = time.monotonic() + 10
            while (byte(dev, CONTERM) & 8, byte(dev, REZ)) != (0, mode):
                self.assertLess(time.monotonic(), end, "not as TOS had it")
            if machine == "tt":
                self.assertFalse(port_a(dev) & 0x40, "the speaker is off")
            if videl:  # its exact mode, not only "a mode of a Falcon"
                found = [int(re.search(rf"(?i)^{at:08X}: ([0-9a-f]{{2}})", dev.log(), re.M)[1], 16) for at in VIDEL]
                self.assertEqual([byte(dev, at) for at in VIDEL], found)
            self.wait(dev, desktop, limit)
            self.assertIn("GAMES", str(dev.get("ls.cgi", folder="/")))
            self.assertNotIn("Jumping to the booster", dev.log())

    def check_esc(self, machine, limit):
        with emu.Device(name=machine + "-esc", machine=machine) as dev:
            self.wait(dev, drawn, limit)
            dev.press(ESC)
            end = time.monotonic() + limit
            while "Jumping to the booster" not in dev.log():
                self.assertLess(time.monotonic(), end, dev.log()[-1000:])
                time.sleep(0.3)

    def test_st(self):
        self.check_way_out("st", 30)
        self.check_esc("st", 30)

    def test_mega_ste(self):
        self.check_way_out("megaste", 30)
        # At 16 MHz and with its cache on, as only a patched TOS starts it
        with emu.Device(name="megaste-speed", machine="megaste",
                        at_start=[f"w b ${MEGASTE_SPEED:x} 3", f"m ${MEGASTE_SPEED:x}-${MEGASTE_SPEED + 1:x}"]) as dev:
            self.wait(dev, drawn, 30)
            self.assertRegex(dev.log(), "(?i)ff8e21: 03")
            self.assertEqual(byte(dev, MEGASTE_SPEED), 0)
            dev.press(SPACE)
            self.wait(dev, desktop, 30)
            self.assertEqual(byte(dev, MEGASTE_SPEED), 3)

    def test_tt(self):
        self.check_way_out("tt", 200, mode=4)  # its TOS waits long for a hard disk
        self.check_esc("tt", 60)

    def test_falcon(self):
        self.check_way_out("falcon-vga", 120, mode=3)
        self.check_esc("falcon-rgb", 60)

    def test_same_screen_as_an_st(self):
        with emu.Device(name="st-screen") as dev:
            self.wait(dev, drawn, 15)
            time.sleep(1)
            wanted = dev.screen()
        for machine in ("st-mono", "tt", "tt-mono", "falcon-vga", "falcon-rgb"):
            with self.subTest(machine), emu.Device(name=machine + "-screen", machine=machine) as dev:
                self.wait(dev, lambda rows: shown(rows, wanted), 60)


if __name__ == "__main__":
    unittest.main()
