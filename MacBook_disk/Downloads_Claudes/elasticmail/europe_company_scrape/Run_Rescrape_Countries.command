#!/bin/bash
# Re-scrape Europe countries whose first-pass results were junk (DuckDuckGo
# block from ~24 Sep). DuckDuckGo only, country region, 2 workers, blocked
# searches are retried later instead of lost. Safe to stop and restart.
#
# Run AFTER the current remaining-countries scrape has finished (Belgium done),
# from an internet connection DuckDuckGo is not blocking (e.g. phone hotspot).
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

mkdir -p logs
LOG="logs/rescrape_$(date +%Y%m%d_%H%M%S).log"

echo "=============================================="
echo " Europe RE-SCRAPE (junk-result countries)"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Log   : $LOG"
echo "=============================================="
echo ""
echo "Starting in 5 seconds... (Ctrl+C to cancel)"
sleep 5

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

"${CAFFEINATE[@]}" "$PYTHON" -u run_rescrape_countries.py "$@" 2>&1 | tee -a "$LOG"
EXIT_CODE=${PIPESTATUS[0]}

echo ""
echo "Exit code: $EXIT_CODE"
if [ "$EXIT_CODE" -eq 3 ]; then
  echo "DuckDuckGo is blocking this connection. Switch network and run again."
fi
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
