#!/bin/bash
# Gmail only, no Elastic verify. Cap 10000. ntfy + caffeinate.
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
echo " InternSafari Colleges - Gmail only, no verify"
echo " Folder: $(pwd) | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College email send (Gmail only, 10000)" -- \
  "$PYTHON" -u send_emails.py --limit 10000 --no-prompt --gmail-no-verify
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
