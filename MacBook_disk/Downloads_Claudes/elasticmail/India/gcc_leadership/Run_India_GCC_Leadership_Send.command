#!/bin/bash
# Send ALL pending India GCC Senior Leadership emails.
# Source: data/gcc_companies_india.db (company-domain emails only, max 5 per company)
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found."
  read -r -p "Press Enter to close..."
  exit 1
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " India GCC - Senior Leadership outreach"
echo " Flow: verify -> send Valid only"
echo " Source: data/gcc_companies_india.db"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"$PYTHON" ../../block_already_sent_gcc.py
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
