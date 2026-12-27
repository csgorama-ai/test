#!/bin/bash
# Auto-generated Mac launcher from send_staffing_cv.bat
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




LOCKFILE="${TMPDIR:-/tmp}/$SCRIPT_NAME.lock"
if [ ! -e "${LOCKFILE}" ]; then
  true  # would goto lock_acquired
fi
echo "============================================================"
echo "WARNING: This launcher [%~n0] might already be running."
echo "If it was closed unexpectedly, this lock file still exists."
echo "============================================================"
read -r -p "Do you want to proceed anyway? (Y/N): " OVERRIDE
if [[ "${OVERRIDE}" == "Y" ]]; then
  true  # goto lock_acquired
fi
echo "Exiting..."
exit 1
# --- label:lock_acquired ---
echo "Lock" > "${LOCKFILE}"


cd "$SCRIPT_DIR/.."



PY="python"



echo "============================================================"

echo "  Staffing USA — scrape US staffing firms and send CV"

echo "  Folder: %CD%"

echo

echo "  Step 1: Seed Google search queries (static list)"

echo "  Step 2: Scrape Job Portals (Dice, TechFetch, ZipRecruiter, Indeed) + find emails"

echo "  Step 3: Scrape Google staffing company websites (US + Europe) for emails"

echo "  Step 4: Send emails via Brevo (Limit auto-calculated based on active Brevo accounts)"

echo

echo "  Database: data\db\staffing_usa.db"

echo "  Config:   config\sender_config.json"

echo "  Dice:     config\dice_credentials.json"

echo "============================================================"

echo

read -r -p "Press Enter to continue..." _



echo "Seeding search queries..."

# BAT: ${PY} -m staffing.staffing_pipeline seed-keywords --no-nvidia --region "United States"

# BAT: if errorlevel 1 goto :finish



echo

echo "Running Dice scrape + Google scrape + send..."

# BAT: ${PY} -m staffing.staffing_pipeline run --region "United States" --no-nvidia-praise --no-nvidia-seed --browser auto



# --- label:finish ---

EXIT_CODE="${ERRORLEVEL}"

echo

echo "============================================================"

if [[ "${EXIT_CODE}" == "0" ]]; then
  echo "  Finished OK"
  # ) else (
  echo "  Exit code %EXIT_CODE%"
fi

echo "  Logs: %CD%\logs\"

echo "============================================================"

echo

read -r -p "Press Enter to continue..." _



rm -f "${LOCKFILE}"
# BAT: exit /b ${EXIT_CODE}


