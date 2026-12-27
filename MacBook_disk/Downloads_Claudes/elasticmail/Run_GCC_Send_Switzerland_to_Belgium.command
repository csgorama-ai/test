#!/bin/bash
# Unattended sequential GCC verify+send:
#   Czechia → Switzerland → Romania → Netherlands → Italy → Hungary →
#   Portugal → Spain → Germany → France → Finland → Denmark → Belgium
#
# Skips Slovakia / Ireland / Poland / Austria / UK
# (Ireland: run separately after its scrape finishes).
# Waits for each country's scrape DB to finish before sending that country
# (so safe to start while later countries are still scraping).
#
# Plug into AC power; lid can stay closed (caffeinate).
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd .. && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " Europe GCC send — Czechia → Belgium (no Ireland)"
echo " Sequential: one country after another"
echo " Waits for scrape ready per country"
echo " Skip: Slovakia, Ireland, Poland, Austria, UK"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate"
echo "=============================================="
echo ""
echo "Starting in 5 seconds... (Ctrl+C to cancel)"
sleep 5

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

"${CAFFEINATE[@]}" "$PYTHON" run_remaining_gcc_sends.py "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
echo "Log folder: $(pwd)/logs/"
exit "$EXIT_CODE"
