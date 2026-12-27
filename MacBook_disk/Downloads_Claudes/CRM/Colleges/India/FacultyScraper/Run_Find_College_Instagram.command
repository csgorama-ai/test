#!/bin/bash
# Find Instagram handles of India colleges. ntfy + caffeinate.
set +e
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
echo " India colleges — Instagram handle search"
echo " Python: $PYTHON | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College Instagram scrape" -- "$PYTHON" find_college_instagram.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Export:  $PYTHON find_college_instagram.py --export output/college_instagram.csv"
read -r -p "Press Enter to close..."
exit "$RC"
