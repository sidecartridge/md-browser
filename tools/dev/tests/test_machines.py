"""The app on an ST, a TT and a Falcon: its screen, its keys and its pages."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import emu  # noqa: E402

BLANK, BLACK = "." * 320, "#" * 320
ESC, SPACE = 0x01, 0x39


def shown(rows, wanted):
    """Whether the picture `wanted` is in `rows`, which can have more lines."""
    return any(rows[y:y + len(wanted)] == wanted for y in range(len(rows) - len(wanted) + 1))


def drawn(rows):
    """The QR screen, on any machine: its title is white on black, at the top."""
    return rows[0].count("#") > 100


def desktop(rows):
    """GEM's menu bar: white, with a black line below it."""
    return rows[0] == BLANK and BLACK in rows[8:14]


class Machines(unittest.TestCase):
    def wait(self, dev, right, limit):
        end = time.monotonic() + limit
        while not right(rows := dev.screen()):
            self.assertTrue(dev.alive(), "the firmware stopped")
            self.assertLess(time.monotonic(), end, "\n" + "\n".join(rows))
            time.sleep(0.5)
        return rows

    def check_way_out(self, machine, limit):
        with emu.Device(name=machine, machine=machine) as dev:
            (dev.sd / "GAMES").mkdir()
            self.assertIn("GAMES", str(dev.get("ls.cgi", folder="/")))
            self.assertIn(b"</html>", dev.raw("browser_home.shtml"))
            self.wait(dev, drawn, limit)
            dev.press(SPACE)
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

    def test_tt(self):
        self.check_way_out("tt", 200)  # its TOS waits long for a hard disk
        self.check_esc("tt", 60)

    def test_falcon(self):
        self.check_way_out("falcon-vga", 120)
        self.check_esc("falcon-rgb", 60)

    def test_same_screen_as_an_st(self):
        with emu.Device(name="st-screen") as dev:
            wanted = self.wait(dev, drawn, 15)
        for machine in ("tt", "falcon-vga", "falcon-rgb"):
            with self.subTest(machine), emu.Device(name=machine + "-screen", machine=machine) as dev:
                self.wait(dev, drawn, 60)
                time.sleep(1)
                # v3.0.0 takes their modes for an ST's low or high resolution
                self.assertFalse(shown(dev.screen(), wanted), "cured: make this assertTrue")


if __name__ == "__main__":
    unittest.main()
