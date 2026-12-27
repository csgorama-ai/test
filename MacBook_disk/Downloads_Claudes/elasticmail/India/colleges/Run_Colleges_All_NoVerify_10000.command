#!/bin/bash
# All domains, no Elastic verify. Cap 10000. ntfy + caffeinate.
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
echo " InternSafari Colleges - ALL domains, no verify"
echo " Folder: $(pwd) | Phone: ntfy"
echo "=============================================="
echo ""

"$PYTHON" reset_verify_skipped.py
run_notified "College email send (all domains, 10000)" -- \
  "$PYTHON" -u send_emails.py --limit 10000 --no-prompt --no-verify
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
