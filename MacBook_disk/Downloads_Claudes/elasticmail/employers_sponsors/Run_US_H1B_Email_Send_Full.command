#!/bin/bash
# Double-click in Finder to run a full production send (all pending up to cycle_limit).
# Uses tiered rate limits from mail_config.json. Keeps Mac awake with caffeinate.
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found. Install Python 3 or set PYTHON."
  read -r -p "Press Enter to close..."
  exit 1
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " US H1B Elastic Email - FULL production run"
echo " Flow: verify 1000 -> send Valid only"
echo " Soft-stop after 20,000 (then decide on plan)"
echo " Skips shared do-not-email responders"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo " Rate limits: see mail_config.json rate_limits"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_h1b_emails.py --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
