#!/bin/bash
# Shortcut: GCC send for Switzerland (script lives under elasticmail/Switzerland/).
# Scraping is separate — use Run_Scrape_Switzerland.command in this folder.
cd "$(dirname "$0")/../../Switzerland" || exit 1
if [ -x "./Run_Switzerland_Employers_Full.command" ]; then
  exec "./Run_Switzerland_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Switzerland (from elasticmail/Switzerland)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
