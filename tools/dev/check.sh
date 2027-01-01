#!/usr/bin/env bash
#
# check.sh: every check that needs no hardware, in about four minutes.
#
#   tools/dev/check.sh            build the firmware for EmuMD, then all the
#                                 suites in tools/dev/tests, each on an
#                                 emulated device of its own
#   tools/dev/check.sh NAME...    only the suites whose names contain NAME
#
# JOBS suites run at once (default: 4): more overload the computer, and then
# waits run out in the suites and in whatever else runs there.
#
# Exits 0 only when everything passed. Each suite's output is in
# tools/dev/logs/check/, its cards, flash and pictures in runs/ there; the next
# check clears both. The device build is build.sh's, not checked here.

set -uo pipefail
cd "$(dirname "$0")/../.."
LOGS=tools/dev/logs/check
mkdir -p "$LOGS"
rm -f "$LOGS"/*.out
export EMU_RUNS="$PWD/$LOGS/runs"  # the cards and flash of this check only
rm -rf "$EMU_RUNS"
started=$SECONDS

if ! tools/dev/mdfw.sh build > "$LOGS/build.out" 2>&1; then
  tail -20 "$LOGS/build.out"
  echo "FAIL  build ($LOGS/build.out)"
  exit 1
fi
[[ -d emu/content/cdn ]] || python3 tools/dev/fetch_content.py --cdn || exit 1

pids=() names=()
# The suites' own guards stop their Hatari and Chrome.
trap 'kill "${pids[@]}" 2>/dev/null; echo "interrupted"; exit 130' INT TERM HUP
for file in tools/dev/tests/test_*; do
  name=$(basename "$file"); name=${name%.*}
  if (($#)); then
    wanted=no
    for part in "$@"; do [[ $name == *"$part"* ]] && wanted=yes; done
    [[ $wanted == yes ]] || continue
  fi
  case $file in
    *.py)  run=(python3 "$file") ;;
    *.mjs) run=(node --test --test-timeout=150000 "$file") ;;
    *) continue ;;
  esac
  while (($(jobs -rp | wc -l) >= ${JOBS:-4})); do sleep 0.2; done
  "${run[@]}" > "$LOGS/$name.out" 2>&1 &
  pids+=($!); names+=("$name")
done
((${#pids[@]})) || { echo "no suite matches: $*"; exit 1; }

failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then
    echo "ok    ${names[$i]}"
  else
    echo "FAIL  ${names[$i]} ($LOGS/${names[$i]}.out)"
    grep -aE "^(FAIL|ERROR|not ok|UNEXPECTED)|^ +error:|^[A-Za-z]*Error:" "$LOGS/${names[$i]}.out" | head -12
    failed=1
  fi
done
echo "$((SECONDS - started)) s"
exit $failed
