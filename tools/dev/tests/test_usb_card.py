"""The USB drive's code tells the computer when the card refuses a write."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "rp" / "src" / "usb_mass.c"


class UsbCard(unittest.TestCase):
    def test_a_write_the_card_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A copy: beside the source are the headers for the RP2040
            shutil.copyfile(SOURCE, Path(tmp) / "usb_mass_copy.c")
            subprocess.run(["cc", "-w", "-I", HERE / "usb_card", "-I", tmp, HERE / "usb_card" / "main.c",
                            "-o", f"{tmp}/usb"], check=True)
            run = subprocess.run([f"{tmp}/usb"], capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
