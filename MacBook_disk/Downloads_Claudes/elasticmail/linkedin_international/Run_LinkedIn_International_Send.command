#!/bin/bash
# LinkedIn international: guess emails → Elastic verify → send Valid only
cd "$(dirname "$0")" || exit 1

PYTHON="/Users/sandeepjain/Downloads/Claudes/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="${PYTHON:-python3}"
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " LinkedIn International (name-based)"
echo " Guess → Elastic verify → send Valid"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" -u send_emails.py --no-prompt "$@"
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
