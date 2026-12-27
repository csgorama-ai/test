#!/bin/bash
# Rescrape India colleges that previously failed OR finished with 0 emails
# (~17.5k failed + ~12.9k empty ≈ 30k). Improved crawler:
#   - keeps placement/admission/mail@ role addresses (include_generic)
#   - more contact/placement probe paths
#   - dismisses common popups via Playwright when needed
#   - falls back to Internet Archive (Wayback) if live site is down
#
# Do NOT run while another heavy scrape is already using the machine/network
# unless you intend to share bandwidth.
#
# Double-click or: open this .command from Finder.
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

CONFIG="config/scrape_config_rescrape_misses.json"

echo "=============================================="
echo " India faculty scrape — RESCRAPE MISSES"
echo " Target: failed + done-with-0-emails"
echo " Config: $CONFIG"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""
echo "Step 1/2: re-queue misses (does not start crawl yet)..."
"$PYTHON" scrape_faculty_emails.py --config "$CONFIG" --requeue-misses
RC1=$?
if [ "$RC1" -ne 0 ]; then
  echo "Re-queue failed (exit $RC1)."
  read -r -p "Press Enter to close..."
  exit "$RC1"
fi

echo ""
echo "Starting crawl in 5 seconds... (Ctrl+C to cancel)"
sleep 5

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "Step 2/2: scrape pending with improved fetcher..."
"${CAFFEINATE[@]}" "$PYTHON" scrape_faculty_emails.py --config "$CONFIG"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Tip: install browser support once if missing:"
echo "  $PYTHON -m pip install playwright && $PYTHON -m playwright install chromium"
read -r -p "Press Enter to close..."
exit "$RC"
