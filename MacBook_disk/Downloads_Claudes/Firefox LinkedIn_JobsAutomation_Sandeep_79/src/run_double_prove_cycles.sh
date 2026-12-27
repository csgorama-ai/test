#!/bin/zsh
# Run the Easy Apply cycle immediately (no wait): ONE cycle of 4 waves by default (user 2026-12-23; ~2 h, done by ~09:30
# for the 07:00 run, so the 08:30+ Naukri / Twitter / ATS schedules are not blocked).
# Second cycle only on request: LINKEDIN_CYCLES=2 (e.g. an overnight run).
# Wave 1 force-apply=1 is encoded in run_easy_apply_firefox.py / FORCE_APPLY_TARGET.
# Used by LaunchAgent daily 07:00 and by arm_double_prove_overnight.sh after its wait.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
BETWEEN_CYCLE_BUFFER_SECS=$((15 * 60))
LINKEDIN_CYCLES="${LINKEDIN_CYCLES:-1}"

# Ensure python3 from python.org framework is found under launchd.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

mkdir -p "$ROOT/logs"
STAMP="$(date '+%Y%m%d_%H%M%S')"
LOG="$ROOT/logs/double_prove_cycles_${STAMP}.log"
exec > >(tee -a "$LOG") 2>&1

echo "DOUBLE_PROVE_START $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "ROOT=$ROOT"
echo "LOG=$LOG"
echo "Cycles this run: ${LINKEDIN_CYCLES} (set LINKEDIN_CYCLES=2 for a second cycle)."

pkill -f 'run_easy_apply_firefox.py' 2>/dev/null || true
sleep 1

echo "STARTING_PROVE_CYCLE_1 $(date '+%Y-%m-%d %H:%M:%S')"
LINKEDIN_PROVE_CYCLE=1 caffeinate -dims python3 src/run_easy_apply_firefox.py
code1=$?
echo "CYCLE_1_END code=$code1 $(date '+%Y-%m-%d %H:%M:%S')"

if [ "$LINKEDIN_CYCLES" -lt 2 ]; then
  echo "ONE_CYCLE_MODE — no second cycle."
  echo "DOUBLE_PROVE_DONE code=$code1 $(date '+%Y-%m-%d %H:%M:%S %Z')"
  exit "$code1"
fi

if [ "$code1" -eq 0 ]; then
  echo "CYCLE_1_CLEAN — ${BETWEEN_CYCLE_BUFFER_SECS}s buffer before CYCLE_2"
  sleep "$BETWEEN_CYCLE_BUFFER_SECS"
  echo "STARTING_PROVE_CYCLE_2 $(date '+%Y-%m-%d %H:%M:%S')"
  LINKEDIN_PROVE_CYCLE=2 caffeinate -dims python3 src/run_easy_apply_firefox.py
  code2=$?
  echo "CYCLE_2_END code=$code2 $(date '+%Y-%m-%d %H:%M:%S')"
  echo "DOUBLE_PROVE_DONE code=$code2 $(date '+%Y-%m-%d %H:%M:%S %Z')"
  exit "$code2"
fi

echo "CYCLE_1_NOT_CLEAN — skipping second cycle (fix/limit)."
echo "DOUBLE_PROVE_DONE code=$code1 $(date '+%Y-%m-%d %H:%M:%S %Z')"
exit "$code1"
