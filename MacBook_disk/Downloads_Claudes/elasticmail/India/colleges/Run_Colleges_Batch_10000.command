#!/bin/bash
# Double-click to send the next batch of up to 10000 college emails.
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
echo " InternSafari Colleges - batch of 10000"
echo " Folder: $(pwd)"
echo " Sleep: caffeinate | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College email send (10000)" -- \
  "$PYTHON" -u send_emails.py --limit 10000 --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
