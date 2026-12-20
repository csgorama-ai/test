#!/bin/bash
# Find X (Twitter) handles of India govt bodies and officers across all functions
# (central ministries, state departments, officer roles) via Bing searches
# (config/search_config.json), then each new handle's public x.com profile
# (name, bio, location, website, followers, joined, Government badge ...).
# Results -> data/govt_edu_handles.db (x_handles + x_profiles). Resumable: Ctrl+C any time, run again.
# Emails jainsandeep729@gmail.com at 25% / 50% / 75% / finish (Jobs/email_notify.py).
#
# Extra args pass through, e.g.:  --group ministry officer_collector --limit 20
#                                 --profiles-only   (no searches, only missing profiles)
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
echo " India govt (all functions) — X handles + profiles"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

# Wait for other searches (same search engines) to finish first
WAIT_FOR="find_college_instagram.py|find_college_x.py|find_college_facebook.py|run_startup_lists.py"
CHECK_EVERY=600
while pgrep -f "$WAIT_FOR" >/dev/null 2>&1; do
  echo "$(date '+%Y-%m-%d %H:%M') Another search scraper still running — checking again in $((CHECK_EVERY / 60)) min"
  "${CAFFEINATE[@]}" sleep "$CHECK_EVERY"
done
echo "$(date '+%Y-%m-%d %H:%M') No other search running — starting X handle search"
echo ""

"${CAFFEINATE[@]}" "$PYTHON" find_govt_x_handles.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Export:  $PYTHON find_govt_x_handles.py --export output/govt_x_handles.csv --account-type govt_body officer"
read -r -p "Press Enter to close..."
exit "$RC"
