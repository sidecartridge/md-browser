"""rp/src/settings built by itself, with the compiler's memory checker: what
flash holds after the last setting is not read past its end."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FLASH_H = """#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>
extern uint8_t *FLASH;
#define XIP_BASE ((uintptr_t)FLASH)
static inline void flash_range_erase(uint32_t o, size_t n) { memset(FLASH + o, 0xff, n); }
static inline void flash_range_program(uint32_t o, const uint8_t *d, size_t n) { memcpy(FLASH + o, d, n); }
static inline uint32_t save_and_disable_interrupts(void) { return 0; }
static inline void restore_interrupts(uint32_t i) { (void)i; }
"""
MAIN_C = """#include "settings.h"
uint8_t *FLASH;
int main(void) {
  // The version's mark, then letters to the end of the sector: every byte is
  // right for a key, and none ends it.
  SettingsConfigEntry mark = {"MAGICVERSION", 0, "305397761"};
  SettingsConfigEntry defaults[] = {{"FOLDER", 1, "/test"}, {"MODE", 0, "255"}};
  SettingsContext settings = {0};
  FLASH = malloc(4096);
  memset(FLASH, 'A', 4096);
  memcpy(FLASH, &mark, sizeof(mark));
  if (settings_init(&settings, defaults, 2, 0, 4096, 0x1234, 1) < 0) return 2;
  return strcmp(settings_find_entry(&settings, "FOLDER")->value, "/test") != 0;
}
"""


class SettingsMemory(unittest.TestCase):
    def test_key_without_an_end(self):
        with tempfile.TemporaryDirectory(prefix="md-browser-settings-") as tmp:
            tmp = Path(tmp)
            (tmp / "hardware").mkdir()
            for name in ("resets.h", "sync.h", "watchdog.h"):
                (tmp / "hardware" / name).touch()
            (tmp / "hardware" / "flash.h").write_text(FLASH_H)
            (tmp / "main.c").write_text(MAIN_C)
            settings = ROOT / "rp" / "src" / "settings"
            subprocess.run(["cc", "-g", "-w", "-fshort-enums", "-fsanitize=address", "-I", tmp, "-I", settings, tmp / "main.c",
                            settings / "settings.c", "-o", tmp / "main"], check=True)
            run = subprocess.run([tmp / "main"], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr[:600])


if __name__ == "__main__":
    unittest.main()
