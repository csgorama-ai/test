#!/bin/bash
# Auto-generated Mac launcher from scrape_india_govt_state_officer_contacts.bat
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .sh)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi
LOCKFILE="${TMPDIR:-/tmp}/${SCRIPT_NAME}.lock"

if [ -e "$LOCKFILE" ]; then
  echo "WARNING: This launcher [$SCRIPT_NAME] might already be running."
  read -r -p "Do you want to proceed anyway? (Y/N): " OVERRIDE
  if [[ ! "$OVERRIDE" =~ ^[Yy]$ ]]; then
    echo "Exiting..."
    exit 1
  fi
fi
echo "Lock" > "$LOCKFILE"
trap 'rm -f "$LOCKFILE"' EXIT

cd "%~dp0.."

echo
echo
echo "============================================================"
echo "============================================================"
echo
echo
echo "============================================================"
echo "============================================================"
echo
echo

"$PYTHON" scrape_india_govt_contacts.py --category sg --status
"$PYTHON" scrape_india_govt_contacts.py --category sg --reset
"$PYTHON" scrape_india_govt_contacts.py --category sg --export-csv data/state_officers.csv
"$PYTHON" scrape_india_govt_contacts.py --category sg
"$PYTHON" "%~dp0check_scrape_remaining.py" --category sg

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
