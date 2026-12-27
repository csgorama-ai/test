#!/bin/bash
# Part 1 — NEW India employers: search → website → emails + phones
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
echo " India NEW employers + phones (Part 1)"
echo " DB: data/companies_india.db"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" -u scrape_new_with_phones.py --workers 1
EXIT_CODE=$?
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
