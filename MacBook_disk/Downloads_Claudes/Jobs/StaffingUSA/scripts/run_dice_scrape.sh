#!/bin/bash
# Auto-generated Mac launcher from run_dice_scrape.bat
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

echo "  Staffing USA — Dice employer scrape"

echo "  Folder: %CD%"

echo

echo "  Each run:"

echo "    1. Collect 5 employer names from Dice job listings"

echo "    2. Google each as \"{name} USA staffing\""

echo "    3. Extract email from website (landing or contact page)"

echo "    4. Save to data\db\staffing_usa.db"

echo

echo "  Credentials: config\dice_credentials.json (optional login)"

echo "  Logs:        logs\staffing_dice_*.log"

echo "============================================================"

echo

read -r -p "Press Enter to continue..." _



# BAT: ${PY} -m staffing.dice_scraper --limit 5 --browser auto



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


