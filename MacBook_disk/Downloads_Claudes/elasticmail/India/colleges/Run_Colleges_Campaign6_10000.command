#!/bin/bash
# Double-click to send college emails (PlacementHub Campaign 6 — BIZATHON invite).
# Uses caffeinate + ntfy phone notifications (Mac topic).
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
echo " PlacementHub Colleges - Campaign 6 (batch 10000)"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "Campaign 6 college send (10000)" -- \
  "$PYTHON" -u send_emails.py --campaign campaign_6 --limit 10000 --no-prompt --no-verify
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
