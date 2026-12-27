#!/bin/bash
cd "$(dirname "$0")" || exit 1
CLAUDES="/Users/sandeepjain/Downloads/Claudes"
# shellcheck source=/dev/null
source "$CLAUDES/ntfy/run_helpers.sh"
PYTHON="${PYTHON:-$CLAUDES/.venv/bin/python}"
[ -x "$PYTHON" ] || PYTHON="python3"
echo "InternSafari Colleges - reset Gmail Unknown | ntfy"
run_notified "College reset Gmail Unknown" -- "$PYTHON" reset_gmail_unknown.py
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
echo "Next: run a college batch send"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
