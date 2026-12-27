#!/bin/bash
# Shortcut: GCC send for Netherlands (script lives under elasticmail/Netherlands/).
# Scraping is separate — use Run_Scrape_Netherlands.command in this folder.
cd "$(dirname "$0")/../../Netherlands" || exit 1
if [ -x "./Run_Netherlands_Employers_Full.command" ]; then
  exec "./Run_Netherlands_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Netherlands (from elasticmail/Netherlands)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
