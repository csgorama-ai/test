#!/bin/bash
# Double-click to send the next batch of 1000 employer hire-intern emails (InternSafari).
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
echo " InternSafari Hire Interns - batch of 1000"
echo " Folder: $(pwd)"
echo " Includes India (Naukri) + other India company DBs"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo " Run again for the next 1000 (e.g. 2000 employers = 2 runs)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --limit 1000 --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
