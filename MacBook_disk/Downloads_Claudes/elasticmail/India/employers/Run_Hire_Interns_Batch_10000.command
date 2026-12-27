#!/bin/bash
# Double-click to send the next batch of up to 10000 employer hire-intern emails.
# Flow: verify 1000 -> send Valid, repeat until cycle cap 10000.
# Sources: India Naukri + India Companies + India Startups only.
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
echo " InternSafari Hire Interns - batch of 10000"
echo " Folder: $(pwd)"
echo " Sources: India Naukri + Companies + Startups"
echo " Flow: verify 1000, then send Valid (x10)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo " Run again for the next 10000"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --limit 10000 --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
