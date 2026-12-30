"""A card that stops answering is started again: reads go on, writes that were lost are told."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "rp" / "src" / "cardguard.c"


class CardGuard(unittest.TestCase):
    def test_a_card_that_gets_stuck(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copyfile(SOURCE, Path(tmp) / "cardguard_copy.c")
            shutil.copyfile(SOURCE.parent / "include" / "cardguard.h", Path(tmp) / "cardguard.h")
            subprocess.run(["cc", "-w", "-I", HERE / "card_guard", "-I", tmp, HERE / "card_guard" / "main.c",
                            "-o", f"{tmp}/guard"], check=True)
            run = subprocess.run([f"{tmp}/guard"], capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
