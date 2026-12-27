#!/bin/bash
# Auto-generated Mac launcher from 00_MASTER_ENRICH_CAREERS_ALL_COUNTRIES.bat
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

cd "$SCRIPT_DIR"

echo "========================================================================================="
echo "========================================================================================="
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
echo
echo
echo
echo "========================================================================================="
echo "========================================================================================="

"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/data/australia_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/data/austria_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/data/belgium_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/data/czechia_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/data/finland_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/data/france_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/data/germany_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/data/ireland_dete_sponsors.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/data/italy_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/data/newzealand_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/data/norway_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/data/poland_work_permit_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/data/portugal_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/data/romania_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/data/singapore_mom_sponsors.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/data/spain_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/data/sweden_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/data/switzerland_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/data/uk_sponsored_employers.db"
"$PYTHON" "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db"

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
