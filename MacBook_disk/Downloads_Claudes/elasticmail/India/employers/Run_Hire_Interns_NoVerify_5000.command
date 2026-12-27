#!/bin/bash
# Next batch of up to 5000 India employer hire-intern emails (NO Elastic verify).
# Uses active_campaign campaign_4 (fresh tracking table = full repeat eligible).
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
echo " InternSafari Hire Interns - NO VERIFY - 5000"
echo " Campaign: campaign_4 (email_sent_campaign_4)"
echo " Folder: $(pwd)"
echo " Elastic verify: OFF"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" -u send_emails_no_verify.py --limit 5000 --no-prompt --campaign campaign_4
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
