#!/bin/bash
# Pumble DM digest launcher (macOS/Linux). No prompts.
#   ./run.sh             -> runs DEFAULT_CHANNEL for DEFAULT_DAYS
#   ./run.sh saad        -> overrides the channel
#   ./run.sh saad 30     -> overrides channel and days
# Channel names come from channels.json.
DEFAULT_CHANNEL="shreekar"
DEFAULT_DAYS="14"

cd "$(dirname "$0")" || exit 1
CH="${1:-$DEFAULT_CHANNEL}"
DAYS="${2:-$DEFAULT_DAYS}"

python3 run_digest.py "$CH" --days "$DAYS" --open
status=$?
if [ $status -ne 0 ]; then
    echo
    echo "Run failed. See the message above."
fi
echo
read -r -p "Press Enter to close..." _
exit $status
