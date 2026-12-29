"""Settings kept across an update: flash as other versions leave it."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import md_settings as ms  # noqa: E402
from emu import Device  # noqa: E402


class Settings(unittest.TestCase):
    def test_flash_from_other_versions(self):
        with Device(name="settings") as dev:
            flash = bytearray((dev.dir / "flash.bin").read_bytes())
            made_up = dev.dir / "made_up.bin"
            log = dev.log()
        # Nothing but zeros after the last setting, and as many defaults as
        # were saved: neither the heap nor what follows the list
        counts = []
        for start in (ms.GLOBAL, ms.app_sector(flash)):
            saved = ms.entries(flash, start)
            counts.append(str(len(saved) - 1))  # the version's mark is one
            rest = flash[start + len(saved) * ms.ENTRY:start + ms.SECTOR]
            self.assertEqual(sum(byte != 0 for byte in rest), 0, hex(start))
        self.assertEqual(re.findall(r"Default entries count: (\d+)", log)[-2:], counts)

        app = ms.app_sector(flash)
        flash = bytearray(ms.set_values(flash, {"FOLDER": "/mine"}))
        # Versions up to v2.1.1 wrote unused memory after the last setting,
        # so a key there may have no terminator.
        end = app + len(ms.entries(flash, app)) * ms.ENTRY
        flash[end:app + ms.SECTOR] = b"\xa5" * (app + ms.SECTOR - end)
        # A later Booster with settings this app does not know, ahead of the
        # Wi-Fi name.
        kept = ms.entries(flash, ms.GLOBAL)
        ssid = next(off for off, key, _, _ in kept if key == "WIFI_SSID")
        entry = bytes(flash[ssid:ssid + ms.ENTRY])
        for n in range(3):
            new = bytearray(entry)
            new[:ms.KEY] = f"NEW_SETTING_{n}".encode().ljust(ms.KEY, b"\0")
            flash[ssid + n * ms.ENTRY:ssid + (n + 1) * ms.ENTRY] = new
        entry = entry[:ms.KEY + ms.TYPE] + b"my network".ljust(ms.ENTRY - ms.KEY - ms.TYPE, b"\0")
        flash[ssid + 3 * ms.ENTRY:ssid + 4 * ms.ENTRY] = entry
        flash[ssid + 4 * ms.ENTRY:ms.GLOBAL + ms.SECTOR] = b"\xa5" * (ms.GLOBAL + ms.SECTOR - ssid - 4 * ms.ENTRY)
        made_up.write_bytes(flash)
        with Device(name="settings", flash=made_up) as dev:
            log = dev.log()
        self.assertRegex(log, r"FOLDER\b.*/mine")
        self.assertRegex(log, r"WIFI_SSID\b.*my network")


if __name__ == "__main__":
    unittest.main()
