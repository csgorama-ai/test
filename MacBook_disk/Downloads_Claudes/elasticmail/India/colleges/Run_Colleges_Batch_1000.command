#!/bin/bash
cd "$(dirname "$0")" || exit 1
CLAUDES="/Users/sandeepjain/Downloads/Claudes"
# shellcheck source=/dev/null
source "$CLAUDES/ntfy/run_helpers.sh"
PYTHON="${PYTHON:-$CLAUDES/.venv/bin/python}"
[ -x "$PYTHON" ] || PYTHON="python3"
echo "InternSafari Colleges - batch 1000 | ntfy + caffeinate"
run_notified "College email send (1000)" -- \
  "$PYTHON" -u send_emails.py --limit 1000 --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
