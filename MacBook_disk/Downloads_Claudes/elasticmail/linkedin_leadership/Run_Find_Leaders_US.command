#!/bin/bash
# LinkedIn leadership finder — United_States, up to 4500 companies
# (keeps headroom under Bright Data free-tier ~5000 API calls)
cd "$(dirname "$0")" || exit 1
PYTHON="/Users/sandeepjain/Downloads/Claudes/.venv/bin/python"
[[ -x "$PYTHON" ]] || PYTHON=python3
if command -v caffeinate >/dev/null 2>&1; then CAFFEINATE=(caffeinate -dims); else CAFFEINATE=(); fi
echo "LinkedIn leadership finder — United_States (limit 4500)"
"${CAFFEINATE[@]}" "$PYTHON" -u find_leaders.py --country United_States --limit 4500 "$@"
echo "Exit: $?"
read -r -p "Press Enter to close..."
