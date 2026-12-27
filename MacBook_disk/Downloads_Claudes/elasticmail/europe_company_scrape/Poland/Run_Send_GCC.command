#!/bin/bash
# Shortcut: GCC send for Poland (script lives under elasticmail/Poland/).
# Scraping is separate — use Run_Scrape_Poland.command in this folder.
cd "$(dirname "$0")/../../Poland" || exit 1
if [ -x "./Run_Poland_Employers_Full.command" ]; then
  exec "./Run_Poland_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Poland (from elasticmail/Poland)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
