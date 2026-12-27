#!/bin/bash
# Poland company + email scrape via DuckDuckGo (city × industry).
# Keeps Mac awake with caffeinate so lid can stay closed on AC power.
cd "$(dirname "$0")" || exit 1

ROOT="$(cd .. && pwd)"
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
echo " Europe scrape — Poland (DuckDuckGo)"
echo " city × industry → SERP (5 pages) → site emails"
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
