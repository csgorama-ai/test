#!/bin/bash
# Auto-generated Mac launcher from 00_MASTER_AUTOMATED_POPULATE_ALL_22_COUNTRIES.bat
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

cd "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA"

echo "========================================================================="
echo "========================================================================="
echo "========================================================================="
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo
echo "========================================================================="
echo "========================================================================="

"$PYTHON" populate_canada_final.py
"$PYTHON" setup_us_h1b_data.py
"$PYTHON" populate_netherlands_ind.py
"$PYTHON" populate_ireland_dete.py
"$PYTHON" populate_singapore_mom.py
"$PYTHON" populate_australia_sponsors.py
"$PYTHON" populate_austria_sponsors.py
"$PYTHON" populate_belgium_sponsors.py
"$PYTHON" populate_czechia_sponsors.py
"$PYTHON" populate_finland_sponsors.py
"$PYTHON" populate_france_sponsors.py
"$PYTHON" populate_germany_sponsors.py
"$PYTHON" populate_italy_sponsors.py
"$PYTHON" populate_newzealand_sponsors.py
"$PYTHON" populate_poland_work_permits.py
"$PYTHON" populate_portugal_sponsors.py
"$PYTHON" populate_romania_sponsors.py
"$PYTHON" populate_spain_sponsors.py
"$PYTHON" populate_sweden_sponsors.py
"$PYTHON" populate_switzerland_sponsors.py

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
