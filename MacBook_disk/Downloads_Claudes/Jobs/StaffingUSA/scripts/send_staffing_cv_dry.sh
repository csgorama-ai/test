#!/bin/bash
# Auto-generated Mac launcher from send_staffing_cv_dry.bat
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

TEST_EMAIL="sandeepjain200019@gmail.com"

echo "============================================================"
echo "  Staffing USA — DRY RUN"
echo "  Folder: %CD%"
echo
echo "  1. Scrape ONE US staffing company website"
echo "  2. Send ONE test email to %TEST_EMAIL%"
echo "     (uses scraped company in template; does not mark DB sent)"
echo "============================================================"
echo
read -r -p "Press Enter to continue..." _

# BAT: ${PY} -m staffing.staffing_pipeline seed-keywords --no-nvidia --region "United States" --industry us_it_staffing

# BAT: ${PY} -m staffing.staffing_pipeline run --region "United States" --industry us_it_staffing --max-companies 1 --max-queries 5 --send-limit 1 --test-to ${TEST_EMAIL} --no-nvidia-praise --no-nvidia-seed --browser auto

EXIT_CODE="${ERRORLEVEL}"
echo
echo "============================================================"
if [[ "${EXIT_CODE}" == "0" ]]; then
  echo "  Dry run finished OK — check %TEST_EMAIL%"
  # ) else (
  echo "  Exit code %EXIT_CODE%"
fi
echo "============================================================"
echo
read -r -p "Press Enter to continue..." _

rm -f "${LOCKFILE}"
# BAT: exit /b ${EXIT_CODE}

