#!/bin/bash
# Scrape phone numbers for India employers (Internsafar / PlacementHub).
# Source websites: data/companies_india.db → company_phones table.
cd "$(dirname "$0")" || exit 1

PYTHON="/Users/sandeepjain/Downloads/Claudes/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="${PYTHON:-python3}"
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " India EXISTING employer phones (Part 2)"
echo " DB: data/companies_india.db (company_phones)"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" -u scrape_phones.py --workers 1
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
