#!/bin/bash
# Shortcut: GCC send for United_Kingdom (script lives under elasticmail/United_Kingdom/).
# Scraping is separate — use Run_Scrape_United_Kingdom.command in this folder.
cd "$(dirname "$0")/../../United_Kingdom" || exit 1
if [ -x "./Run_United_Kingdom_Employers_Full.command" ]; then
  exec "./Run_United_Kingdom_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — United_Kingdom (from elasticmail/United_Kingdom)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
