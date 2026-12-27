#!/bin/bash
# Auto-generated Mac launcher from new_combined_daily.bat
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

PY="python"
# BAT: where py >nul 2>&1 && set "PY=py -3"

CVL_DIR="$SCRIPT_DIR/"
ZEROCLONE_DIR="$SCRIPT_DIR/../zeroclone"

# --- label:MENU ---
clear
echo
echo " ========================================================================"
echo "  DAILY COMBINED MENU  (no scraper)"
echo "  CVL:    %CVL_DIR%"
echo "  Clone:  %ZEROCLONE_DIR%"
echo " ========================================================================"
echo
echo "  [1] Zeroclone run_cycle     Zeroclone_Menu [1]->[1]  / run_cycle.bat"
echo "  [2] CVL check bounces       CVL_Menu [5]  check_bounces.py"
echo "  [3] CVL pipeline summary    reads pre-saved DB snapshot  instant"
echo "  [4] CVL send campaigns      CVL_Menu [2]->[2]  send_linkedin -n 5"
echo "  [5] CVL pool sender         send_validated_pool.py  validated leftovers"
echo "  [0] Exit"
echo
echo "  Suggested order:  [2] -> [1] -> [3] -> [4] -> [5] optional"
echo
CHOICE=""
read -r -p ""  Select option: "" CHOICE
if [[ "${CHOICE}" == "1" ]]; then
  true  # goto T1_ZEROCLONE
fi
if [[ "${CHOICE}" == "2" ]]; then
  true  # goto T2_BOUNCES
fi
if [[ "${CHOICE}" == "3" ]]; then
  true  # goto T3_SUMMARY
fi
if [[ "${CHOICE}" == "4" ]]; then
  true  # goto T4_SEND
fi
if [[ "${CHOICE}" == "5" ]]; then
  true  # goto T5_POOL_MENU
fi
# BAT: if "${CHOICE}"=="0" exit /b 0
# goto MENU

# --- label:T1_ZEROCLONE ---
clear
echo
echo " Running Zeroclone run_cycle (extract + validate + DB + views)..."
echo
if [ ! -e "%ZEROCLONE_DIR%/run_cycle.bat" ]; then
  echo " ERROR: Not found: %ZEROCLONE_DIR%\run_cycle.bat"
  # goto PAUSE_MENU
fi
# BAT: pushd "${ZEROCLONE_DIR}"
bash "run_cycle.sh" "$@"
ZC_ERR="!ERRORLEVEL!"
# BAT: popd
# BAT: if "!ZC_ERR!"=="" set "ZC_ERR=0"
echo
echo " ------------------------------------------------------------------------"
# BAT: if not "!ZC_ERR!"=="0" (
echo " Zeroclone finished with exit code !ZC_ERR!."
# BAT: ) else (
echo " Zeroclone run_cycle finished successfully."
# BAT: )
echo " Press any key to return to daily menu..."
read -r -p "Press Enter to continue..." _
# goto MENU

# --- label:T2_BOUNCES ---
clear
echo
echo " Running check_bounces.py - IMAP scan all Gmail profiles..."
echo
# BAT: call ${PY} check_bounces.py
ERR="${ERRORLEVEL}"
# BAT: if not "${ERR}"=="0" echo  check_bounces.py finished with exit code ${ERR}.
# goto PAUSE_MENU

# --- label:T3_SUMMARY ---
clear
echo
echo " Pipeline summary from pre-saved DB snapshot - instant..."
echo " Snapshot refreshes after bounces [2] or zeroclone [1]"
echo
# BAT: call ${PY} scripts\print_pipeline_summary.py
ERR="${ERRORLEVEL}"
# BAT: if not "${ERR}"=="0" echo  summary finished with exit code ${ERR}.
# goto PAUSE_MENU

# --- label:T4_SEND ---
clear
echo
echo " Running send_linkedin_campaigns_params.py - ALL countries, 5 per profile..."
echo
# BAT: call ${PY} send_linkedin_campaigns_params.py -n 5
ERR="${ERRORLEVEL}"
# BAT: if not "${ERR}"=="0" echo  send finished with exit code ${ERR}.
# goto PAUSE_MENU

# --- label:T5_POOL_MENU ---
clear
echo
echo " VALIDATED POOL SENDER - allowlisted addresses not yet in email_attempts"
echo " Optional after main campaign [4] to drain pool_sendable leftovers."
echo
echo "  [1] Default - 5 per Gmail profile"
echo "  [2] Ignore progress JSON - use when progress file blocks valid leftovers"
echo "  [0] Back to daily menu"
echo
PCH=""
read -r -p ""  Select option: "" PCH
if [[ "${PCH}" == "1" ]]; then
  true  # goto T5_POOL_DEFAULT
fi
if [[ "${PCH}" == "2" ]]; then
  true  # goto T5_POOL_IGNORE_JSON
fi
if [[ "${PCH}" == "0" ]]; then
  true  # goto MENU
fi
# goto T5_POOL_MENU

# --- label:T5_POOL_DEFAULT ---
clear
echo
echo " Running send_validated_pool.py - 5 per profile..."
echo
# BAT: call ${PY} send_validated_pool.py -n 5
ERR="${ERRORLEVEL}"
# BAT: if not "${ERR}"=="0" echo  pool send finished with exit code ${ERR}.
# goto PAUSE_MENU

# --- label:T5_POOL_IGNORE_JSON ---
clear
echo
echo " Running send_validated_pool.py - 5 per profile, ignore progress JSON..."
echo
# BAT: call ${PY} send_validated_pool.py -n 5 --ignore-progress-json
ERR="${ERRORLEVEL}"
# BAT: if not "${ERR}"=="0" echo  pool send finished with exit code ${ERR}.
# goto PAUSE_MENU

# --- label:PAUSE_MENU ---
echo
echo " ------------------------------------------------------------------------"
echo " Script finished. Results retained on screen."
echo " Press any key to return to daily menu..."

rm -f "${LOCKFILE}"
read -r -p "Press Enter to continue..." _
# goto MENU


