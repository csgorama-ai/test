#!/bin/zsh
# Keep this Mac awake until you stop the script (Ctrl+C).
# Run in a separate Terminal tab while Easy Apply (or anything else) runs:
#   ./keep_awake.sh
#
# -d  display sleep off
# -i  idle sleep off
# -m  disk idle sleep off
# -s  system sleep off while on AC power
# No child command — caffeinate just holds assertions until exit.

set -euo pipefail

echo "keep_awake: caffeinate -dims holding sleep off (AC: -s included)."
echo "keep_awake: leave this window open; Ctrl+C to allow sleep again."
echo "keep_awake: started $(date '+%Y-%m-%d %H:%M:%S')"

caffeinate -dims

echo "keep_awake: stopped $(date '+%Y-%m-%d %H:%M:%S') — sleep allowed again."
