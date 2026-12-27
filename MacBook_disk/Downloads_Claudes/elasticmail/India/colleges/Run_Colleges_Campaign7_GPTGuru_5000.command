#!/bin/bash
# Double-click to send college emails (PlacementHub Campaign 7 - GPT GURU AI problem-solving contest invite).
# User 2026-12-17: 5000 per run; run it again for the next 5000 (already-sent colleges are skipped, table
# email_sent_campaign_7). The FIRST email of each run is BCC'd to csgorama@gmail.com (monitor_email).
# Poster attached (templates/campaign_7/GPT_Guru_Poster.png); registration = reply by 2 January 2027.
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
echo " PlacementHub Colleges - Campaign 7 GPT GURU (batch 5000)"
echo " Folder: $(pwd)"
echo " First email BCC: csgorama@gmail.com"
echo " Sleep prevention: caffeinate"
echo "=============================================="
echo ""
run_notified "GPT GURU college emails (5000)" -- \
  "$PYTHON" -u send_emails.py --campaign campaign_7 --limit 5000 --no-prompt --no-verify
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
