#!/bin/bash
# Auto-generated Mac launcher from 01_POPULATE_GovData_UK_Sponsors_Database_GOVERNMENT_DATABASE.bat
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
TMPDIR="${TMPDIR:-/tmp}"


echo "========================================================================="
echo "      POPULATING UK LICENSED SPONSORS DATABASE"
echo "========================================================================="
echo

cd "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors"
bash "01_Download_UK_Sponsors.sh" "$@"

echo
echo "========================================================================="
echo "Population complete for UK Licensed Sponsors!"
echo "========================================================================="
read -r -p "Press Enter to continue..." _

