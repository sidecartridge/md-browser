#!/usr/bin/env bash
#
# mdfw.sh: emumd's mdfw (emu/emumd/tools/mdfw), run from the repository's root
# with this project's own emumd cache, so it uses the Hatari fork that the
# submodule pins. Every argument is passed on.
#
# Usage:  tools/dev/mdfw.sh build
#         tools/dev/mdfw.sh run [--headless --frames N --screenshot out.png]

set -euo pipefail

DEV="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DEV/../.." && pwd)"
export EMUMD_CACHE="$DEV/builds/emumd-cache"
cd "$ROOT"

# The web pages are embedded in fsdata_srv.c, which CMake generates: do it here
# too, when a page is newer, so the bench never serves yesterday's page.
FSDATA=rp/src/fsdata_srv.c
if [[ ! -f "$FSDATA" || -n "$(find rp/src/fs rp/src/external -newer "$FSDATA" -type f -print -quit)" ]]; then
  mkdir -p build/fsdata_work
  perl rp/src/external/generate_fsdata.pl rp/src/external/makefsdata rp/src/fs "$PWD/$FSDATA" "$PWD/build/fsdata_work"
fi
exec "$ROOT/emu/emumd/tools/mdfw" "$@"
