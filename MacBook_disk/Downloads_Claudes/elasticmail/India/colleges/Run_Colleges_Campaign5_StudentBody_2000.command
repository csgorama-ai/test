#!/bin/bash
# Campaign 5: SQLite dedupe + send. ntfy + caffeinate.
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
echo " PlacementHub — Campaign 5 (dedupe + send 2000)"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

if [ -f data/student_body_campaign_5.csv ]; then
  run_notified "Campaign 5 import CSV tracking" -- \
    "$PYTHON" -u import_campaign5_csv_to_db.py || true
fi

run_notified "Campaign 5 SQLite dedupe" -- \
  "$PYTHON" -u dedupe_campaign_emails.py --campaign campaign_5
DEDUPE_CODE=$?
if [ "$DEDUPE_CODE" -ne 0 ]; then
  echo "Dedupe failed (exit $DEDUPE_CODE). Send aborted."
  read -r -p "Press Enter to close this window..."
  exit "$DEDUPE_CODE"
fi

run_notified "Campaign 5 student-body send (2000)" -- \
  "$PYTHON" -u send_emails.py --campaign campaign_5 --limit 2000 --no-prompt --no-verify
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
