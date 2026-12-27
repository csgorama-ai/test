#!/bin/bash
# List which country DBs the international sender will use (no sending).
cd "$(dirname "$0")" || exit 1
PYTHON="${PYTHON:-python3}"
"$PYTHON" send_emails.py --list-sources
echo ""
read -r -p "Press Enter to close this window..."
