#!/bin/bash
# Startup LIST scrape for all countries: "list of startups in <country/city>",
# accelerator portfolios, award finalists, ecosystem maps, local-language lists
# -> every company website on those pages -> contact emails.
# Results go into each country's companies_*.db (country GCC senders pick them up).
# Safe to stop and restart. Run one country only:  ... --countries Ireland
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
LOG="logs/startup_lists_$(date +%Y%m%d_%H%M%S).log"

echo "=============================================="
echo " Startup LIST scrape — all countries"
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

"${CAFFEINATE[@]}" "$PYTHON" -u run_startup_lists.py "$@" 2>&1 | tee -a "$LOG"
EXIT_CODE=${PIPESTATUS[0]}

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
