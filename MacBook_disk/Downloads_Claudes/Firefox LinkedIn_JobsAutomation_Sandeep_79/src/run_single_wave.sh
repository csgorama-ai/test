#!/bin/zsh
# 2026-12-26 (user): ONE Easy Apply wave per scheduled run; the 4 waves are separate launchd jobs, hours apart
# (03:10, 10:45, 18:30, 23:50) instead of one 2-hour run with 15-min gaps.  Usage: run_single_wave.sh <1-4>
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
WAVE="${1:-1}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/single_wave${WAVE}_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$LOG") 2>&1
echo "SINGLE_WAVE_START wave=$WAVE $(date '+%Y-%m-%d %H:%M:%S %Z')"
pkill -f 'run_easy_apply_firefox.py' 2>/dev/null || true
sleep 1
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 30   # 2026-12-26 user: every process has a hard stop
LINKEDIN_SINGLE_WAVE="$WAVE" LINKEDIN_PROVE_CYCLE=1 caffeinate -dims python3 src/run_easy_apply_firefox.py
code=$?
echo "SINGLE_WAVE_DONE wave=$WAVE code=$code $(date '+%Y-%m-%d %H:%M:%S %Z')"
exit "$code"
