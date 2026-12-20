#!/bin/bash
# Find X (Twitter) handles of India govt education / skills bodies and IAS officers
# via Bing searches (config/search_config.json: national queries + per-state templates).
# Results -> data/govt_edu_handles.db (x_handles). Resumable: Ctrl+C any time, run again.
# Emails jainsandeep729@gmail.com at 50% / 75% / finish (Jobs/email_notify.py).
#
# Extra args pass through, e.g.:  --group national --limit 20
# Do NOT run while another scraper is using the search engines.
#
# Double-click or: open this .command from Finder.
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " Govt education / skills — X handle search"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

# Wait for the college Instagram search (same search engine) to finish first
WAIT_FOR="find_college_instagram.py"
CHECK_EVERY=600
while pgrep -f "$WAIT_FOR" >/dev/null 2>&1; do
  echo "$(date '+%Y-%m-%d %H:%M') Instagram search still running — checking again in $((CHECK_EVERY / 60)) min"
  "${CAFFEINATE[@]}" sleep "$CHECK_EVERY"
done
echo "$(date '+%Y-%m-%d %H:%M') No other search running — starting X handle search"
echo ""

"${CAFFEINATE[@]}" "$PYTHON" find_govt_x_handles.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Export:  $PYTHON find_govt_x_handles.py --export output/govt_x_handles.csv --category official person"
read -r -p "Press Enter to close..."
exit "$RC"
