#!/bin/zsh
# Wake the Cursor agent every few minutes while unattended prove testing runs.
# Does not start LinkedIn itself — the agent owns run/fix/restart.
# Stop with Ctrl+C.

set -euo pipefail
INTERVAL_SEC="${1:-300}"
echo "unattended_prove_watch: ticking every ${INTERVAL_SEC}s (Ctrl+C to stop)"
echo "unattended_prove_watch: started $(date '+%Y-%m-%d %H:%M:%S')"
while true; do
  sleep "$INTERVAL_SEC"
  echo "AGENT_LOOP_TICK_linkedin_prove {\"prompt\":\"Unattended LinkedIn Easy Apply prove: check the live 5x2 cycle. If all 5 waves passed 2/2, ntfy PROVE 100% CLEAN and stop. If a wave failed or the process is dead: diagnose logs (especially click-walk clicks/merge counts), fix script bugs, commit, wait 15 minutes interwave buffer, restart caffeinate python3 src/run_easy_apply_firefox.py, and keep going without asking the user. Do not wait for approval to edit the script.\"}"
done
