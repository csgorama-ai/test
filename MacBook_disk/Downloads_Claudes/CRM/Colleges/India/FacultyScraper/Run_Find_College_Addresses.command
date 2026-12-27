#!/bin/bash
# Scrape India college postal addresses for envelope labels. ntfy + caffeinate.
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
echo " India colleges — postal address scrape"
echo " Table: college_postal_addresses"
echo " Python: $PYTHON | Phone: ntfy"
echo "=============================================="
echo ""

run_notified "College postal address scrape" -- \
  "$PYTHON" find_college_addresses.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Status:  $PYTHON find_college_addresses.py --status"
echo "Sample:  $PYTHON find_college_addresses.py --sample"
read -r -p "Press Enter to close..."
exit "$RC"
