#!/bin/bash
# Mac launcher: USA + Canada GovData website + contact email scrape.
#
# 1. Canada: refresh employer list from the official TFWP Positive LMIA list
#    (open.canada.ca, latest 9 quarters, High Wage + Global Talent Stream only)
#    - new employers are queued as pending.
# 2. Canada, then USA (H1B): search websites for pending rows and rows earlier
#    marked NOT_FOUND, then scrape their contact emails.
#
# Search rotates Seznam / Brave / Mojeek (Jobs/multi_search.py) with per-engine
# pacing and cooldowns - no Google, Bing or DuckDuckGo, no VPN IP rotation needed.
# A result is only accepted when its domain matches the company name.
# If every engine is paused, companies stay pending, so just run this again later.
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .command)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi
LOCKFILE="${TMPDIR:-/tmp}/${SCRIPT_NAME}.lock"
EUROPE_LOCK="${TMPDIR:-/tmp}/Run_Retry_NotFound_Websites_Europe.lock"

if [ -e "$LOCKFILE" ]; then
  echo "WARNING: This launcher [$SCRIPT_NAME] might already be running."
  read -r -p "Do you want to proceed anyway? (Y/N): " OVERRIDE
  if [[ ! "$OVERRIDE" =~ ^[Yy]$ ]]; then
    echo "Exiting..."
    exit 1
  fi
fi
if [ -e "$EUROPE_LOCK" ]; then
  echo "WARNING: The Europe retry scrape is still running."
  echo "         Both use the same search engines, so both will pause more often."
  read -r -p "Start USA + Canada anyway? (Y/N): " OVERRIDE
  if [[ ! "$OVERRIDE" =~ ^[Yy]$ ]]; then
    echo "Exiting..."
    exit 1
  fi
fi
echo "Lock" > "$LOCKFILE"
trap 'rm -f "$LOCKFILE"' EXIT

WRAPPERS=(
  GovData_Canada_LMIA/enrich_canada_lmia.py
  GovData_US_H1B/enrich_us_h1b.py
)

echo
echo "======================================================"
echo "  USA + CANADA GOVDATA - WEBSITES + CONTACT EMAILS"
echo "======================================================"
echo "  Search: Seznam, Brave, Mojeek (no Google/Bing/DuckDuckGo)"
echo "  Countries: ${#WRAPPERS[@]} (Canada first, then USA)"

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "  Sleep prevention: caffeinate (lid can stay closed on AC power)"
echo

echo "------------------------------------------------------"
echo "  $(date '+%Y-%m-%d %H:%M:%S')  START  Canada LMIA employer list refresh"
echo "------------------------------------------------------"
(cd "$SCRIPT_DIR/GovData_Canada_LMIA" && "$PYTHON" populate_canada_open_data.py --streams "High Wage,Global Talent Stream,Talent mondial")
echo "  $(date '+%Y-%m-%d %H:%M:%S')  END    Canada LMIA employer list refresh (exit $?)"

for W in "${WRAPPERS[@]}"; do
  echo
  echo "------------------------------------------------------"
  echo "  $(date '+%Y-%m-%d %H:%M:%S')  START  $W"
  echo "------------------------------------------------------"
  (cd "$SCRIPT_DIR/$(dirname "$W")" && "${CAFFEINATE[@]}" "$PYTHON" "$(basename "$W")" --workers 4 --retry-not-found)
  echo "  $(date '+%Y-%m-%d %H:%M:%S')  END    $W (exit $?)"
done

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
