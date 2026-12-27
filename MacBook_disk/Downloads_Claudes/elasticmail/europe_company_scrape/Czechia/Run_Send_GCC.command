#!/bin/bash
# Shortcut: GCC send for Czechia (script lives under elasticmail/Czechia/).
# Scraping is separate — use Run_Scrape_Czechia.command in this folder.
cd "$(dirname "$0")/../../Czechia" || exit 1
if [ -x "./Run_Czechia_Employers_Full.command" ]; then
  exec "./Run_Czechia_Employers_Full.command"
fi
PYTHON="${PYTHON:-python3}"
if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi
echo "GCC send — Czechia (from elasticmail/Czechia)"
"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close..."
exit "$EXIT_CODE"
