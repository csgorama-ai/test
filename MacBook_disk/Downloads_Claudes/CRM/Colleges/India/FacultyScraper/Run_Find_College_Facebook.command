#!/bin/bash
# Find Facebook pages of India colleges. ntfy + caffeinate.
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
echo " India colleges — Facebook page search"
echo " Python: $PYTHON | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College Facebook scrape" -- "$PYTHON" find_college_facebook.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Export:  $PYTHON find_college_facebook.py --export output/college_facebook.csv --primary-only"
read -r -p "Press Enter to close..."
exit "$RC"
