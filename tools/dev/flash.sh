#!/bin/bash
# Build the RP firmware, flash it through the Debug Probe and check that the RP runs it.
#
#   tools/dev/flash.sh <release|debug> [--build-only]
#
# Builds in tools/dev/builds/<type>, only what changed. It touches neither rp/build nor the submodules, so
# run build.sh once before. A change under target/ needs build.sh too: it writes target_firmware.h.
# Only the app's flash is written: Booster and the settings stay as they are.
# With the USB cable in, eject the card on the computer first: else it was pulled out in use, and is checked for minutes.
#
# Environment: JOBS (default: 4), APP_UUID_KEY (default: the development UUID), OPENOCD and
# PICO_OPENOCD_PATH (see swd.py).
# From md-microfirmware-template's tools/dev/flash.sh (6ae61ed).
set -Eeuo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"

case "${1:-},${2:-}" in
  release,|release,--build-only) export DEBUG_MODE=0 ;;
  debug,|debug,--build-only) export DEBUG_MODE=1 ;;
  *) sed -n '2,/^set/p' "${BASH_SOURCE[0]}" | sed -n 's/^# \{0,1\}//p'; exit 2 ;;
esac
OUT="$HERE/builds/$1"
mkdir -p "$OUT"

for pin in "pico-sdk 2.2.0" "pico-extras sdk-2.2.0" "fatfs-sdk v3.6.2"; do
  set -- "$1" "${2:-}" $pin
  if [ "$(git -C "$REPO/$3" rev-parse HEAD)" != "$(git -C "$REPO/$3" rev-parse "$4^{commit}")" ]; then
    echo "WARNING: $3 is not at $4: run build.sh once" >&2
  fi
done
# As rp/build.sh sets them
export PICO_SDK_PATH="$REPO/pico-sdk" PICO_EXTRAS_PATH="$REPO/pico-extras" FATFS_SDK_PATH="$REPO/fatfs-sdk"
export BOARD_TYPE=pico_w PICO_BOARD=pico_w RELEASE_TYPE=
export APP_UUID_KEY="${APP_UUID_KEY:-44444444-4444-4444-8444-444444444444}"
RELEASE_VERSION="$(tr -d '\r\n ' < "$REPO/version.txt")"
RELEASE_DATE="$(date '+%Y-%m-%d %H:%M:%S')"
export RELEASE_VERSION RELEASE_DATE

cmake -S "$REPO/rp/src" -B "$OUT" -DCMAKE_BUILD_TYPE=Debug > "$OUT/cmake.log" 2>&1 || { tail -20 "$OUT/cmake.log"; exit 1; }
make -C "$OUT" -j"${JOBS:-4}" > "$OUT/make.log" 2>&1 || { grep -n 'error' "$OUT/make.log" | head -30; exit 1; }
arm-none-eabi-size "$OUT/rp.elf"
echo "Built $1 $RELEASE_VERSION ($RELEASE_DATE): $OUT/rp.uf2"
[ "${2:-}" = --build-only ] && exit 0

python3 "$HERE/swd.py" program "$OUT/rp.elf"
python3 "$HERE/swd.py" running "$OUT/rp.elf"
