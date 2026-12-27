#!/bin/bash
# Import / refresh companies into data/gcc_companies_india.db.
# Default file: ~/Downloads/gcc_companies.xlsx (safe to re-run; only new rows are added).
# Other file:   drag it onto this window after launch, or run
#               python3 import_companies.py --file /path/to/more_companies.xlsx
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found."
  read -r -p "Press Enter to close..."
  exit 1
fi

echo "=============================================="
echo " India GCC Leadership - Import companies"
echo " DB: data/gcc_companies_india.db"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""
read -r -p "File to import (Enter = ~/Downloads/gcc_companies.xlsx): " IMPORT_FILE
IMPORT_FILE="${IMPORT_FILE%\"}"
IMPORT_FILE="${IMPORT_FILE#\"}"
IMPORT_FILE="${IMPORT_FILE%\'}"
IMPORT_FILE="${IMPORT_FILE#\'}"
IMPORT_FILE="${IMPORT_FILE% }"

if [ -n "$IMPORT_FILE" ]; then
  "$PYTHON" import_companies.py --file "$IMPORT_FILE"
else
  "$PYTHON" import_companies.py
fi
EXIT_CODE=$?

echo ""
"$PYTHON" send_emails.py --list-sources
echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
