#!/bin/bash
# Mac launcher: re-search websites for Europe GovData companies earlier marked
# NOT_FOUND (DuckDuckGo was blocked), then scrape their contact emails.
#
# Search rotates Seznam / Brave / Mojeek (Jobs/multi_search.py) with per-engine
# pacing and cooldowns — no Google, Bing or DuckDuckGo, no VPN IP rotation needed.
# A result is only accepted when its domain matches the company name.
# If every engine is paused, companies stay pending (not re-marked NOT_FOUND),
# so just run this again later.
#
# Order: most missing websites first; UK last (~47k rows, about a day).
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

WRAPPERS=(
  GovData_Norway_Sponsors/enrich_norway_sponsors.py
  GovData_Netherlands_IND/enrich_netherlands_ind.py
  GovData_Denmark_SIRI/enrich_denmark_siri.py
  GovData_Sweden_Sponsors/enrich_sweden_sponsors.py
  GovData_Germany_Sponsors/enrich_germany_sponsors.py
  GovData_Portugal_Sponsors/enrich_portugal_sponsors.py
  GovData_Czechia_Sponsors/enrich_czechia_sponsors.py
  GovData_Italy_Sponsors/enrich_italy_sponsors.py
  GovData_Ireland_DETE/enrich_ireland_dete.py
  GovData_Romania_Sponsors/enrich_romania_sponsors.py
  GovData_France_Sponsors/enrich_france_sponsors.py
  GovData_Belgium_Sponsors/enrich_belgium_sponsors.py
  GovData_Finland_Sponsors/enrich_finland_sponsors.py
  GovData_UK_Sponsors/enrich_uk_sponsors.py
)

echo
echo "======================================================"
echo "  EUROPE GOVDATA - RETRY NOT_FOUND WEBSITES + EMAILS"
echo "======================================================"
echo "  Search: Seznam, Brave, Mojeek (no Google/Bing/DuckDuckGo)"
echo "  Countries: ${#WRAPPERS[@]} (UK last)"

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "  Sleep prevention: caffeinate (lid can stay closed on AC power)"
echo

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
