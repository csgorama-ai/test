#!/bin/bash
# Find Twitter / X handles of India colleges via web search. ntfy + caffeinate.
# Do NOT run while another scraper is hammering the same search engines.
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="/Users/sandeepjain/Downloads/Claudes"
# shellcheck source=/dev/null
source "$CLAUDES/ntfy/run_helpers.sh"

if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " India colleges — Twitter / X handle search"
echo " Results DB: data/college_twitter.db (separate)"
echo " Source list: faculty_emails.db (read-only)"
echo " Python: $PYTHON | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College Twitter/X scrape" -- \
  "$PYTHON" find_college_twitter.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Status:  $PYTHON find_college_twitter.py --status"
echo "Export:  $PYTHON find_college_twitter.py --export output/college_twitter.csv --primary-only"
read -r -p "Press Enter to close..."
exit "$RC"
