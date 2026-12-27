#!/bin/bash
# Unattended sequential scrape for remaining Europe countries (each keeps its own DB).
# Skips Poland, Austria, United_Kingdom by default (already scraped).
# Plug into AC power; lid can stay closed (caffeinate).
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../.. && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " Europe scrape — REMAINING countries (24h+ OK)"
echo " Sequential: one country after another"
echo " Separate DB per country under each folder"
echo " Skip by default: Poland, Austria, UK"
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

"${CAFFEINATE[@]}" "$PYTHON" run_remaining_countries.py "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
echo "Log folder: $(pwd)/logs/"
# No blocking prompt so it can finish overnight without a keyboard.
exit "$EXIT_CODE"
