#!/bin/zsh
# Waits for the one-comment-per-account test (jain35 then internsafar) to finish, then sends one ntfy summary.
# Reads the chained run log (default /tmp/ig_test_run.log). Started in the background; no network use except the ntfy.
LOG="${1:-/tmp/ig_test_run.log}"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# wait until the internsafar step has printed its exit code (or 4 hours max)
for i in $(seq 1 480); do
  grep -q "INTERNSAFAR EXIT" "$LOG" 2>/dev/null && break
  sleep 30
done
sleep 5
summary() {  # $1 = JAIN35|INTERNSAFAR section marker
  awk -v who="$1" '
    /College comments - PlacementHub/ {sec="JAIN35"}
    /College competition comments - Internsafar/ {sec="INTERNSAFAR"}
    sec==who && /Logged in as|Comment posted|comment posted|Commented on|Posting comment|comments limited|BLOCK|Fatal|Not logged in|Comments Posted|commented:/ {print}
  ' "$LOG" | sed -E 's/^[0-9-]+ [0-9:]+ - [A-Z]+ - +//' | tail -6
}
J_EXIT=$(grep -o "JAIN35 EXIT [0-9]*" "$LOG" | awk '{print $3}')
I_EXIT=$(grep -o "INTERNSAFAR EXIT [0-9]*" "$LOG" | awk '{print $3}')
MSG="jain35 (Firefox, PlacementHub lane): exit ${J_EXIT:-?}
$(summary JAIN35)

internsafar (Edge, competition lane): exit ${I_EXIT:-?}
$(summary INTERNSAFAR)

Exit codes: 0 ok, 1 error, 2 Instagram block, 3 block cool-down. Full log: $LOG"
cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags='camera')" \
  "Instagram comment test done" "$MSG"
