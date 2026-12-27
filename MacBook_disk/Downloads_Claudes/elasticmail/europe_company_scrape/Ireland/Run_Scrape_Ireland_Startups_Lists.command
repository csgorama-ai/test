#!/bin/bash
# Ireland GCC startups + list pages scrape:
#   1) list pages ("top Irish fintech startups", accelerator portfolios, directories)
#      -> every company website they link to -> emails
#   2) startup / scale-up / early-stage / spin-out ... x sectors x major cities + nationwide
# Shares the queue in companies_ireland.db with Run_Scrape_Ireland_GCC_Deep.command
# (list queries run first; either launcher finishes the whole queue).
# Keeps Mac awake with caffeinate so lid can stay closed on AC power.
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../../.. && pwd)"
if [ -x "$CLAUDES/.venv/bin/python" ]; then
  PYTHON="$CLAUDES/.venv/bin/python"
elif [ -n "${PYTHON:-}" ]; then
  :
else
  PYTHON="python3"
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " Europe scrape — Ireland STARTUPS + LIST PAGES"
echo " list pages → linked company sites → emails"
echo " startup synonyms × sectors × major cities + nationwide"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" scrape.py --config config_startups.json "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
