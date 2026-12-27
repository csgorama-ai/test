#!/bin/bash
# Unattended overnight scrape/enrich — no Enter prompts, runs until queues empty or 24h.
# Skips UK, US, India colleges (marked done). Use --include-done to force those too.
set +e
ROOT="/Users/sandeepjain/Downloads/Claudes"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT" || exit 1

if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo
echo "========================================================================================="
echo "  OVERNIGHT UNATTENDED SCRAPE (no keyboard needed)"
echo "  - Skips: UK Gov, US H-1B, India college faculty"
echo "  - Runs: other Gov countries + regional colleges + company emails"
echo "  - Stops when queues empty OR after 24 hours"
echo "  - Log: $ROOT/logs/overnight/"
echo "  - Plug in power; lid can stay closed (caffeinate)"
echo "========================================================================================="
echo
echo "Starting in 5 seconds... (Ctrl+C to cancel)"
sleep 5

if command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -dims "$PYTHON" "$ROOT/helper_scripts/overnight_unattended_scrape.py" --max-hours 24 "$@"
else
  exec "$PYTHON" "$ROOT/helper_scripts/overnight_unattended_scrape.py" --max-hours 24 "$@"
fi
