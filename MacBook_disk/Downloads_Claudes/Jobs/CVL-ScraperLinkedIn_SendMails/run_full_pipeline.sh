#!/bin/bash
# Auto-generated Mac launcher from run_full_pipeline.bat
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

cd "$SCRIPT_DIR"
# BAT: chcp 65001 >nul 2>&1

PY="python"

# ========== CONFIG ==========
# Scraper production runs (1, 2, or 3):
SCRAPER_RUNS="2"
# Resume mid-pipeline only if needed:
# set "FROM_STEP=--from-step zeroclone"
# ============================

# BAT: ${PY} scripts\run_full_pipeline.py --scraper-runs ${SCRAPER_RUNS} ${FROM_STEP}
# BAT: exit /b ${ERRORLEVEL}

rm -f "${LOCKFILE}"

