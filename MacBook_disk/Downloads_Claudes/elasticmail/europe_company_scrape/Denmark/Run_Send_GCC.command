#!/bin/bash
# Shortcut: GCC send for Denmark (script lives under elasticmail/Denmark/).
# Scraping is separate — use Run_Scrape_Denmark.command in this folder.
cd "$(dirname "$0")/../../Denmark" || exit 1
if [ -x "./Run_Denmark_Employers_Full.command" ]; then
  exec "./Run_Denmark_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Denmark (from elasticmail/Denmark)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
