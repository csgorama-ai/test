#!/bin/bash
# India recruiters / headhunters scrape (lists + city × keyword).
# Keeps Mac awake with caffeinate so lid can stay closed on AC power.
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../../.. && pwd)"
if [ -x "$CLAUDES/.venv/bin/python" ]; then
  PYTHON="$CLAUDES/.venv/bin/python"
elif [ -n "${PYTHON:-}" ]; then
  :
else
  PYTHON="python3"
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " Recruiter scrape — India (Seznam / Brave / Mojeek)"
echo " recruiter lists + city × keyword → site emails"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" scrape.py "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
