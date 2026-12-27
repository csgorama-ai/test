#!/bin/bash
# Auto-generated Mac launcher from 01_Scrape_College_Emails_Bangladesh.bat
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

cd "/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/Bangladesh"

echo "============================================================"
echo "============================================================"
echo "================================================="
echo "================================================="
echo
echo
echo


# Keep Mac awake for unattended runs (same as faculty scraper).
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "  Sleep prevention: caffeinate (lid can stay closed on AC power)"
echo
"${CAFFEINATE[@]}" "$PYTHON" enrich_emails_bd.py --limit 0 --workers 15

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
