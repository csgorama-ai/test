#!/bin/bash
# Mac launcher: resolve websites + scrape contact emails for SIRI companies
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .sh)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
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

echo
echo "======================================================"
echo "  DENMARK SIRI - ENRICH WEBSITES AND CONTACT EMAILS"
echo "======================================================"


# Keep Mac awake for unattended runs (same as faculty scraper).
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "  Sleep prevention: caffeinate (lid can stay closed on AC power)"
echo
echo "  Website lookup: Wikidata (CVR + name) -> domain guess -> Seznam/Brave/Mojeek search"
echo
"${CAFFEINATE[@]}" "$PYTHON" enrich_denmark_siri.py --workers 4 --retry-not-found

rm -f "$LOCKFILE"
read -r -p "Press Enter to continue..." _
