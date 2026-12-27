#!/bin/bash
# Shortcut: GCC send for Slovakia (script lives under elasticmail/Slovakia/).
# Scraping is separate — use Run_Scrape_Slovakia.command in this folder.
cd "$(dirname "$0")/../../Slovakia" || exit 1
if [ -x "./Run_Slovakia_Employers_Full.command" ]; then
  exec "./Run_Slovakia_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Slovakia (from elasticmail/Slovakia)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
