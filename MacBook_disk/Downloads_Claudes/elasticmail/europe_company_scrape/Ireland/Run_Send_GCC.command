#!/bin/bash
# Shortcut: GCC send for Ireland (script lives under elasticmail/Ireland/).
# Scraping is separate — use Run_Scrape_Ireland.command in this folder.
cd "$(dirname "$0")/../../Ireland" || exit 1
if [ -x "./Run_Ireland_Employers_Full.command" ]; then
  exec "./Run_Ireland_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Ireland (from elasticmail/Ireland)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
