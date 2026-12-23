#!/bin/bash
# Per-developer Pumble reports (developers and chats are listed in team.json). No prompts.
#   ./run_team.sh        -> last DEFAULT_DAYS days
#   ./run_team.sh 30     -> last 30 days
DEFAULT_DAYS="14"

cd "$(dirname "$0")" || exit 1
DAYS="${1:-$DEFAULT_DAYS}"

python3 run_digest.py --team --days "$DAYS" --open
status=$?
if [ $status -ne 0 ]; then
    echo
    echo "Run failed. See the message above."
fi
echo
read -r -p "Press Enter to close..." _
exit $status
