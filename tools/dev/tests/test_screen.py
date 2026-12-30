"""What the ST's own screen shows."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import emu  # noqa: E402

BLANK = "." * 320


class Screen(unittest.TestCase):
    def wait(self, dev, right):
        end = time.monotonic() + 15
        while not right(rows := dev.screen()):
            self.assertLess(time.monotonic(), end, "\n" + "\n".join(rows[:34]))
            time.sleep(0.2)
        return rows

    def test_usb_message_leaves_the_rest_as_it_is(self):
        with emu.Device(name="screen") as dev:
            # The title is the first thing below the top, the address the next
            before = self.wait(dev, lambda rows: rows[0] != BLANK and rows[26] != BLANK)
            self.assertEqual(before[8:23], [BLANK] * 15)
            (dev.dir / "usb-cable").touch()
            shown = self.wait(dev, lambda rows: rows[8:23] != [BLANK] * 15)
            self.assertEqual(shown[:8] + shown[23:], before[:8] + before[23:])
            self.assertEqual((shown[8], shown[22]), (BLANK, BLANK), "no room around the message")
            (dev.dir / "usb-cable").unlink()
            self.assertEqual(self.wait(dev, lambda rows: rows[8:23] == [BLANK] * 15), before)


if __name__ == "__main__":
    unittest.main()
