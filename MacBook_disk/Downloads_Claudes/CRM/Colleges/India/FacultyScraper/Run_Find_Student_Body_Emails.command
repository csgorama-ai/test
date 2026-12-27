#!/bin/bash
# Find Student Council / Union / SAC / E-Cell / Placement emails for India colleges.
# Uses site crawl + Jobs/multi_search.py. Results -> student_body_emails in
# faculty_emails.db. Resumable: Ctrl+C any time, run again to continue.
#
# Extra args pass through, e.g.:  --state Maharashtra --limit 200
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
echo " India colleges — student-body email search"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

# shellcheck source=/dev/null
source "/Users/sandeepjain/Downloads/Claudes/ntfy/run_helpers.sh"

run_notified "Student-body email scrape" -- "$PYTHON" find_student_body_emails.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Status:  $PYTHON find_student_body_emails.py --status"
echo "Export:  $PYTHON find_student_body_emails.py --export output/student_body_emails.csv"
read -r -p "Press Enter to close..."
exit "$RC"
