#!/bin/bash
# Auto-generated Mac launcher from CVL_Menu.bat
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

# --- label:MAIN ---
clear
echo
echo " ========================================================================"
echo "  CVL MENU  -  LinkedIn scraper, validation DB, cold email campaigns"
echo "  Folder: %CD%"
echo " ========================================================================"
echo
echo "  KEY METRIC (after scraper summary or option 6 below):"
echo "    >>> STILL REACHABLE: no successful send, formats not all exhausted"
echo "    (NOT the 7,247 outreach-ready line - that includes already-contacted)"
echo
echo "  [1] LinkedIn scraper          (Playwright - scrape companies/employees)"
echo "  [2] Email campaigns           (send_linkedin_campaigns_params.py)"
echo "  [3] Validated pool sender     (pre-validated addresses only)"
echo "  [4] Database / validation     (sync state + SQL views)"
echo "  [5] Check bounces             (IMAP - update bounced status in DB)"
echo "  [6] Pipeline summary only     (no scrape - shows STILL REACHABLE count)"
echo "  [7] Help - which summary numbers mean what"
echo "  [8] CHEAT SHEET - run order, flags, when to use each script  <-- read this"
echo "  [0] Exit"
echo
read -r -p ""  Select option: "" CHOICE
if [[ "${CHOICE}" == "1" ]]; then
  true  # goto MENU_SCRAPER
fi
if [[ "${CHOICE}" == "2" ]]; then
  true  # goto MENU_EMAIL
fi
if [[ "${CHOICE}" == "3" ]]; then
  true  # goto MENU_POOL
fi
if [[ "${CHOICE}" == "4" ]]; then
  true  # goto MENU_DB
fi
if [[ "${CHOICE}" == "5" ]]; then
  true  # goto RUN_BOUNCES
fi
if [[ "${CHOICE}" == "6" ]]; then
  true  # goto RUN_SUMMARY
fi
if [[ "${CHOICE}" == "7" ]]; then
  true  # goto HELP_METRICS
fi
if [[ "${CHOICE}" == "8" ]]; then
  true  # goto CHEAT_SHEET
fi
# BAT: if "${CHOICE}"=="0" exit /b 0
# goto MAIN

# --- label:MENU_SCRAPER ---
clear
echo
echo " --- LINKEDIN SCRAPER (linkedin_scraper.py) ---"
echo "  WHEN: Fill linkedin_data.db with companies + employees from LinkedIn."
echo "  ORDER: After login works, run TEST once, then PRODUCTION on schedule."
echo "  TIP: Close Chrome fully before USB backup; use Chromium on Windows."
echo
echo "  [1] TEST mode - 1 company, 1 employee (smoke test)"
echo "      Command: %PY% linkedin_scraper.py --browser chromium"
echo
echo "  [2] PRODUCTION - full caps, Chromium - prompts 1, 2, or 3 runs"
echo "      Command: %PY% linkedin_scraper.py --run --browser chromium  (~45 min each)"
echo
echo "  [3] PRODUCTION - full caps, Firefox only"
echo "      Command: %PY% linkedin_scraper.py --run --browser firefox"
echo
echo "  [4] PRODUCTION - try Firefox once, fall back to Chromium"
echo "      Command: %PY% linkedin_scraper.py --run --browser auto"
echo
echo "  [5] Force LinkedIn login screen (switch account), then scrape TEST mode"
echo "      Command: %PY% linkedin_scraper.py --login --browser chromium"
echo
echo "  [6] PRODUCTION + custom Firefox cookie profile path"
echo "      (copies cookies.sqlite from your Firefox profile for Chromium)"
echo
echo "  [7] PRODUCTION - Chromium - NO BEEP (silent mode)"
echo "      Command: %PY% linkedin_scraper.py --run --browser chromium --no-beep"
echo
echo "  [0] Back to main menu"
echo
read -r -p ""  Select option: "" SCH
if [[ "${SCH}" == "1" ]]; then
  true  # goto SCRAPER_TEST
fi
if [[ "${SCH}" == "2" ]]; then
  true  # goto SCRAPER_PROD_CHROMIUM
fi
if [[ "${SCH}" == "3" ]]; then
  true  # goto SCRAPER_PROD_FIREFOX
fi
if [[ "${SCH}" == "4" ]]; then
  true  # goto SCRAPER_PROD_AUTO
fi
if [[ "${SCH}" == "5" ]]; then
  true  # goto SCRAPER_LOGIN
fi
if [[ "${SCH}" == "6" ]]; then
  true  # goto SCRAPER_CUSTOM_PROFILE
fi
if [[ "${SCH}" == "7" ]]; then
  true  # goto SCRAPER_PROD_CHROMIUM_SILENT
fi
if [[ "${SCH}" == "0" ]]; then
  true  # goto MAIN
fi
# goto MENU_SCRAPER

# --- label:SCRAPER_TEST ---
echo
echo " Running TEST scrape..."
# BAT: ${PY} linkedin_scraper.py --browser chromium
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_PROD_CHROMIUM ---
echo
echo " PRODUCTION scrape - Chromium. Each run takes about 45 minutes."
echo " Do not start if another scraper window is already running."
echo
RUNS=""
read -r -p ""  How many runs (1, 2, or 3): "" RUNS
# BAT: if not "${RUNS}"=="1" if not "${RUNS}"=="2" if not "${RUNS}"=="3" (
echo " Invalid entry - using 1 run."
RUNS="1"
# BAT: )
RUN_N="0"
# --- label:SCRAPER_PROD_CHROMIUM_LOOP ---
/a RUN_N+="1"
echo
echo " === Production run %RUN_N% of %RUNS% - Chromium ==="
# BAT: ${PY} linkedin_scraper.py --run --browser chromium
SCR_ERR="${ERRORLEVEL}"
# BAT: if not "${SCR_ERR}"=="0" echo  Run ${RUN_N} finished with exit code ${SCR_ERR}.
# BAT: if ${RUN_N} LSS ${RUNS} (
echo
echo " Run %RUN_N% complete. Next run in 10 seconds - Ctrl+C to stop."
# BAT: timeout /t 10 /nobreak >nul
# goto SCRAPER_PROD_CHROMIUM_LOOP
# BAT: )
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_PROD_CHROMIUM_SILENT ---
echo
echo " Running PRODUCTION scrape - Chromium - NO BEEP..."
# BAT: ${PY} linkedin_scraper.py --run --browser chromium --no-beep
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_PROD_FIREFOX ---
echo
echo " Running PRODUCTION scrape - Firefox..."
# BAT: ${PY} linkedin_scraper.py --run --browser firefox
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_PROD_AUTO ---
echo
echo " Running PRODUCTION scrape - auto browser..."
# BAT: ${PY} linkedin_scraper.py --run --browser auto
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_LOGIN ---
echo
echo " Opening login flow, then TEST scrape..."
# BAT: ${PY} linkedin_scraper.py --login --browser chromium
# goto PAUSE_RETURN_MAIN

# --- label:SCRAPER_CUSTOM_PROFILE ---
read -r -p ""  Firefox profile folder path: "" FFP
echo
echo " Running PRODUCTION scrape with custom profile..."
# BAT: ${PY} linkedin_scraper.py --run --browser chromium --firefox-profile "${FFP}"
# goto PAUSE_RETURN_MAIN

# --- label:MENU_EMAIL ---
clear
echo
echo " --- EMAIL CAMPAIGNS (send_linkedin_campaigns_params.py) ---"
echo "  WHEN: After scrape + validation views; sends guessed emails per company."
echo "  ORDER: Run [4] DB views, then [6] summary, then this. Next day run [5] bounces."
echo "  CONFIG: data\json\credentials_FINAL.json + ..\EmailJson\email_config.json"
echo
echo "  [1] List countries in database (no emails sent)"
echo "      Command: %PY% send_linkedin_campaigns_params.py --list-countries"
echo
echo "  [2] Send to ALL countries - 5 emails per Gmail profile (default)"
echo "      Command: %PY% send_linkedin_campaigns_params.py -n 5"
echo
echo "  [3] Send to ALL countries - 10 emails per Gmail profile"
echo "      Command: %PY% send_linkedin_campaigns_params.py -n 10"
echo
echo "  [4] Custom: pick country + emails per profile (prompts)"
echo
echo "  [5] Interactive sender (older script - prompts in terminal)"
echo "      Command: %PY% send_linkedin_campaigns.py"
echo
echo "  [0] Back"
echo
read -r -p ""  Select option: "" ECH
if [[ "${ECH}" == "1" ]]; then
  true  # goto EMAIL_LIST_COUNTRIES
fi
if [[ "${ECH}" == "2" ]]; then
  true  # goto EMAIL_ALL_N5
fi
if [[ "${ECH}" == "3" ]]; then
  true  # goto EMAIL_ALL_N10
fi
if [[ "${ECH}" == "4" ]]; then
  true  # goto EMAIL_CUSTOM
fi
if [[ "${ECH}" == "5" ]]; then
  true  # goto EMAIL_INTERACTIVE
fi
if [[ "${ECH}" == "0" ]]; then
  true  # goto MAIN
fi
# goto MENU_EMAIL

# --- label:EMAIL_LIST_COUNTRIES ---
# BAT: ${PY} send_linkedin_campaigns_params.py --list-countries
# goto PAUSE_RETURN_MAIN

# --- label:EMAIL_ALL_N5 ---
# BAT: ${PY} send_linkedin_campaigns_params.py -n 5
# goto PAUSE_RETURN_MAIN

# --- label:EMAIL_ALL_N10 ---
# BAT: ${PY} send_linkedin_campaigns_params.py -n 10
# goto PAUSE_RETURN_MAIN

# --- label:EMAIL_CUSTOM ---
read -r -p ""  Country name - exact, or blank for ALL: "" ECOUNTRY
read -r -p ""  Emails per Gmail profile - e.g. 5: "" EN
# BAT: if "${ECOUNTRY}"=="" goto EMAIL_CUSTOM_ALL
# BAT: ${PY} send_linkedin_campaigns_params.py -c "${ECOUNTRY}" -n ${EN}
# goto PAUSE_RETURN_MAIN

# --- label:EMAIL_CUSTOM_ALL ---
# BAT: ${PY} send_linkedin_campaigns_params.py -n ${EN}
# goto PAUSE_RETURN_MAIN

# --- label:EMAIL_INTERACTIVE ---
# BAT: ${PY} send_linkedin_campaigns.py
# goto PAUSE_RETURN_MAIN

# --- label:MENU_POOL ---
clear
echo
echo " --- VALIDATED POOL SENDER (send_validated_pool.py) ---"
echo "  WHEN: Extra sends for zerobounce allowlist NOT yet in email_attempts."
echo "  ORDER: Optional after main campaign [2]; does NOT walk companies again."
echo
echo "  [1] Send - 5 per Gmail profile (default)"
echo "      Command: %PY% send_validated_pool.py -n 5"
echo
echo "  [2] Send - 10 per Gmail profile"
echo "      Command: %PY% send_validated_pool.py -n 10"
echo
echo "  [3] Custom emails per profile (prompt)"
echo
echo "  [4] Send without reading/writing email_progress_linkedin.json"
echo "      Command: %PY% send_validated_pool.py -n 5 --no-progress-json"
echo
echo "  [5] Send ignoring progress JSON only (duplicate risk if unsure)"
echo "      Command: %PY% send_validated_pool.py -n 5 --ignore-progress-json"
echo
echo "  [0] Back"
echo
read -r -p ""  Select option: "" PCH
if [[ "${PCH}" == "1" ]]; then
  true  # goto POOL_N5
fi
if [[ "${PCH}" == "2" ]]; then
  true  # goto POOL_N10
fi
if [[ "${PCH}" == "3" ]]; then
  true  # goto POOL_CUSTOM
fi
if [[ "${PCH}" == "4" ]]; then
  true  # goto POOL_NO_JSON
fi
if [[ "${PCH}" == "5" ]]; then
  true  # goto POOL_IGNORE_JSON
fi
if [[ "${PCH}" == "0" ]]; then
  true  # goto MAIN
fi
# goto MENU_POOL

# --- label:POOL_N5 ---
# BAT: ${PY} send_validated_pool.py -n 5
# goto PAUSE_RETURN_MAIN

# --- label:POOL_N10 ---
# BAT: ${PY} send_validated_pool.py -n 10
# goto PAUSE_RETURN_MAIN

# --- label:POOL_CUSTOM ---
read -r -p ""  Emails per profile: "" PN
# BAT: ${PY} send_validated_pool.py -n ${PN}
# goto PAUSE_RETURN_MAIN

# --- label:POOL_NO_JSON ---
# BAT: ${PY} send_validated_pool.py -n 5 --no-progress-json
# goto PAUSE_RETURN_MAIN

# --- label:POOL_IGNORE_JSON ---
# BAT: ${PY} send_validated_pool.py -n 5 --ignore-progress-json
# goto PAUSE_RETURN_MAIN

# --- label:MENU_DB ---
clear
echo
echo " --- DATABASE / VALIDATION VIEWS ---"
echo "  WHEN: After zeroclone updates employee_email_state.csv (validation run)."
echo "  ORDER: Run BEFORE [6] summary or interpreting STILL REACHABLE counts."
echo
echo "  [1] Sync employee_email_state from zeroclone CSV + rebuild views"
echo "      Command: %PY% scripts\apply_validation_views.py"
echo
echo "  [2] Rebuild views only (skip CSV sync)"
echo "      Command: %PY% scripts\apply_validation_views.py --no-sync-state"
echo
echo "  [0] Back"
echo
read -r -p ""  Select option: "" DCH
if [[ "${DCH}" == "1" ]]; then
  true  # goto DB_SYNC_VIEWS
fi
if [[ "${DCH}" == "2" ]]; then
  true  # goto DB_VIEWS_ONLY
fi
if [[ "${DCH}" == "0" ]]; then
  true  # goto MAIN
fi
# goto MENU_DB

# --- label:DB_SYNC_VIEWS ---
# BAT: ${PY} scripts\apply_validation_views.py
# goto PAUSE_RETURN_MAIN

# --- label:DB_VIEWS_ONLY ---
# BAT: ${PY} scripts\apply_validation_views.py --no-sync-state
# goto PAUSE_RETURN_MAIN

# --- label:RUN_BOUNCES ---
clear
echo
echo " Running check_bounces.py - IMAP scan all Gmail profiles..."
echo
# BAT: ${PY} check_bounces.py
# goto PAUSE_RETURN_MAIN

# --- label:RUN_SUMMARY ---
clear
echo
echo " Pipeline summary from pre-saved DB snapshot - instant..."
echo " Refreshed after bounces [5], zeroclone, or DB views [4]"
echo
# BAT: ${PY} scripts\print_pipeline_summary.py
# goto PAUSE_RETURN_MAIN

# --- label:CHEAT_SHEET ---
clear
echo
echo " ========================================================================"
echo "  CHEAT SHEET - order, parameters, files (for when you forget)"
echo " ========================================================================"
echo
echo " DAILY DEFAULTS (scraper already done — run in this order)"
echo " ---------------------------------------------------------"
echo "  Tool            Batch file                          Menu path"
echo "  ----            ----------                          ---------"
echo "Zeroclone       ..\zeroclone\Zeroclone_Menu.bat     [1] -^" > "[1]"
echo "                  or ..\zeroclone\run_cycle.bat       (direct; same job)"
echo "  CVL bounces      CVL_Menu.bat                        [5]"
echo "  CVL summary      CVL_Menu.bat                        [6]"
echo "CVL send         CVL_Menu.bat                        [2] -^" > "[2]"
echo "CVL pool opt.    CVL_Menu.bat                        [3] -^" > "[1]"
echo "  Zeroclone resume ..\zeroclone\run_cycle_resume.bat   (after Apify quota stop)"
echo
echo " RECOMMENDED RUN ORDER (typical week)"
echo " ------------------------------------"
echo "  1. Scraper [1] -> PRODUCTION Chromium  (--run --browser chromium)"
echo "  2. Zeroclone validation (external) -> updates employee_email_state.csv"
echo "  3. Database [4] only if views not refreshed by zeroclone run_cycle"
echo "  4. Summary [6] -> read >>> STILL REACHABLE  (how many left to pursue)"
echo "  5. Campaign [2] -> [2] send_linkedin_campaigns_params.py -n 5"
echo "  6. Next day: Bounces [5] -> check_bounces.py  (marks bounced in DB)"
echo "  7. Optional: Pool [3] -> [1] send_validated_pool.py  (allowlist leftovers)"
echo "  8. Summary [6] again -> see updated counts"
echo
echo " FIRST TIME / NEW MACHINE"
echo " ------------------------"
echo "  - pip install playwright  &&  playwright install firefox"
echo "  - Log into LinkedIn in Firefox \"scraper\" profile (cookies.sqlite)"
echo "  - Menu [1] TEST scrape (no --run) to verify browser + login"
echo "  - Menu [4] apply views once CSV exists"
echo
echo " SCRIPT QUICK REFERENCE"
echo " ----------------------"
echo "  linkedin_scraper.py"
echo "    (no flags)     TEST: 1 company, 1 employee"
echo "    --run          PRODUCTION limits + backfill zero-employee companies"
echo "    --browser chromium|firefox|auto   default chromium on Windows"
echo "    --login        Force re-login in browser window"
echo "    --firefox-profile PATH   Cookie source for Chromium"
echo "    --summary-only Print pipeline stats only (no browser)"
echo "    --no-beep      Disable all beeps (including company-change beep)"
echo
echo "  send_linkedin_campaigns_params.py"
echo "    -n 5           Max 5 sends per Gmail profile this run"
echo "    -c \"Austria\"   Filter one country (exact name from --list-countries)"
echo "    --list-countries   Print countries and exit"
echo
echo "  send_validated_pool.py"
echo "    -n 5           Sends per profile from zerobounce allowlist only"
echo "    --no-progress-json   Do not touch email_progress_linkedin.json"
echo
echo "  scripts\apply_validation_views.py"
echo "    (default)      Sync zeroclone CSV + create SQL views"
echo "    --no-sync-state   Rebuild views only"
echo
echo "  check_bounces.py   No flags - scans all Gmail in email_config.json"
echo
echo " IMPORTANT FILES"
echo " ---------------"
echo "  data\db\linkedin_data.db              Main database"
echo "  data\json\email_progress_linkedin.json Resume / already-sent tracking"
echo "  ..\EmailJson\email_config.json        Gmail app passwords"
echo "  ..\zeroclone\cycles\state\employee_email_state.csv  Validation state"
echo "  logs\                                 Scraper and sender logs"
echo
echo " WHICH SUMMARY NUMBER TO USE"
echo " ---------------------------"
echo "  >>> STILL REACHABLE  = still worth pursuing (your main \"left to do\")"
echo "  Outreach-ready 7,xxx   = max pool INCLUDES already emailed - do NOT add"
echo
read -r -p "Press Enter to continue..." _
# goto MAIN

# --- label:HELP_METRICS ---
clear
echo
echo " WHICH ROW TO READ"
echo " ================="
echo
echo "  USE THIS (top of summary):"
echo "    >>> STILL REACHABLE: no successful send, formats not all exhausted"
echo "    = employees you can still pursue (no successful send yet,"
echo "      and not stuck after all 4 email format validations failed)."
echo
echo "  NOT your main target:"
echo "    Outreach-ready (domain + name) ... 7,247"
echo "    = maximum pool with domain + name; INCLUDES already contacted"
echo "      and successfully emailed people. Do not treat as \"left to do\"."
echo
echo "  Other useful lines:"
echo "    Never emailed - zero attempts"
echo "    Emailed before but every attempt failed - only bounces, no sent"
echo "    Addresses in send pool - ready to send right now (validated)"
echo "    All format patterns tried - no valid address (excluded from STILL REACHABLE)"
echo
echo "  Run option [6] on main menu to print summary without scraping."
echo
read -r -p "Press Enter to continue..." _
# goto MAIN

# --- label:PAUSE_RETURN_MAIN ---
echo
echo " ------------------------------------------------------------------------"
echo " Script finished. Results retained on screen."
echo " Press any key to close menu and return to command prompt."
read -r -p "Press Enter to continue..." _

rm -f "${LOCKFILE}"
exit 0

