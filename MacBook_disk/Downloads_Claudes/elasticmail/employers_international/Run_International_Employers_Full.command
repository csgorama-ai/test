#!/bin/bash
# Double-click to send ALL pending international employer emails across every
# discovered country DB (Norway, Finland, Germany, Australia, etc.).
# Flow: verify 1000 -> send Valid only; pauses every 100 emails for rate limiting.
# Excludes: US H1B, UK, Indonesia, Nepal, Pakistan, Bangladesh, Sri Lanka.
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
echo " International Employers - FULL multi-country"
echo " Flow: verify 1000 -> send Valid only"
echo " Completes ALL discovered GovData country DBs"
echo " Rate limit: pause every 100 emails"
echo " Excludes: US H1B, UK, regional (ID/NP/PK/BD/LK)"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

# cycle_limit 0 in mail_config = no cap
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
