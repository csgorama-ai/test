#!/bin/bash
# Double-click to retry UK emails that failed due to Elastic Email plan/quota limits.
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found. Install Python 3 or set PYTHON."
  read -r -p "Press Enter to close..."
  exit 1
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " UK Sponsors - RETRY quota-failed emails only"
echo " Folder: $(pwd)"
echo " Config: mail_config_uk.json"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_h1b_emails.py \
  --config mail_config_uk.json \
  --retry-quota-failed \
  --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
