#!/bin/bash
# Double-click to send college emails (PlacementHub Campaign 8 - GPT GURU long invitation).
# User 2026-12-18: 10,000 per run; run it again for the next 10,000 (already-sent colleges are skipped, table
# email_sent_campaign_8; colleges reached by campaign 7 are skipped too). The FIRST email of each run is BCC'd to csgorama@gmail.com (monitor_email).
# Poster attached (templates/campaign_8/GPT_Guru_Poster.png).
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
echo " PlacementHub Colleges - Campaign 8 GPT GURU long invitation (batch 10000)"
echo " Folder: $(pwd)"
echo " First email BCC: csgorama@gmail.com"
echo " Sleep prevention: caffeinate"
echo "=============================================="
echo ""
run_notified "GPT GURU long invitation emails (10000)" -- \
  "$PYTHON" -u send_emails.py --campaign campaign_8 --limit 10000 --no-prompt --no-verify
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
