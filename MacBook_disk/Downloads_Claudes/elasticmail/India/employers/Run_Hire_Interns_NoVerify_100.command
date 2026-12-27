#!/bin/bash
# Double-click: next batch of 100 India employer hire-intern emails (NO Elastic verify).
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../../.. && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " InternSafari Hire Interns - NO VERIFY - batch 100"
echo " Folder: $(pwd)"
echo " Elastic verify: OFF (quota saved for international)"
echo " Run again for the next 100"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails_no_verify.py --limit 100 --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
