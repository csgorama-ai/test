#!/bin/zsh
# Shared hard stop for scheduled jobs (user 2026-12-17: "hard stop on the ATS processes, 30 minutes each").
# Use in a wrapper, right where the real work starts (after its wait for other jobs):
#     source /Volumes/Seagate/Launchers/hard_stop.sh
#     hard_stop_watchdog 30
# After N minutes the watchdog stops everything the wrapper started (python, caffeinate, the browsers they opened -
# the whole process tree), so the wrapper moves on to its summary lines. It never touches processes the wrapper did
# not start (e.g. Sandeep's own browsers). HARD_STOP_DEADLINE (epoch seconds) is set for loops that want to check it.

_hs_kill_tree() {   # $1 = pid: children first, then the process
  local c
  for c in $(pgrep -P "$1" 2>/dev/null); do _hs_kill_tree "$c"; done
  kill -TERM "$1" 2>/dev/null
}

hard_stop_watchdog() {   # $1 = minutes
  # 2026-12-20 fix: it never fired. In zsh a "trap ... EXIT" set inside a function runs when the FUNCTION returns,
  # so the watchdog was killed right after it started. Now there is no trap: the watchdog checks every 20 s and
  # ends by itself as soon as the wrapper is gone. Its own pid ($sysparams[pid]) is left out of the stop list.
  local minutes="${1:-30}" wrapper=$$
  HARD_STOP_DEADLINE=$(( $(date +%s) + minutes * 60 ))
  export HARD_STOP_DEADLINE
  (
    zmodload zsh/system 2>/dev/null
    local me=${sysparams[pid]:-0}
    while kill -0 "$wrapper" 2>/dev/null && [ "$(date +%s)" -lt "$HARD_STOP_DEADLINE" ]; do sleep 20; done
    kill -0 "$wrapper" 2>/dev/null || exit 0          # job ended in time
    kids=$(pgrep -P "$wrapper" 2>/dev/null | grep -vx "$me")
    if [ -n "$kids" ]; then
      echo "$(date '+%H:%M:%S') HARD STOP: ${minutes} min reached - stopping this job (user 2026-12-17)"
      for k in ${=kids}; do _hs_kill_tree "$k"; done
    fi
  ) &!
  HARD_STOP_WATCHDOG_PID=$!
}

hard_stop_left_min() {   # minutes left before the hard stop (0 when past)
  local left=$(( (${HARD_STOP_DEADLINE:-0} - $(date +%s)) / 60 ))
  [ "$left" -lt 0 ] && left=0
  echo "$left"
}
minutes_until() {   # $1 = HH:MM (today; tomorrow when already past by more than 12 h) -> minutes from now (0 when past)
  # 2026-12-28 (user): X jobs run only inside their own time window - the hard stop never goes past the window end.
  local now end
  now=$(date +%s)
  end=$(date -j -f "%Y-%m-%d %H:%M:%S" "$(date '+%Y-%m-%d') $1:00" +%s 2>/dev/null) || { echo 0; return; }
  [ $((now - end)) -gt 43200 ] && end=$((end + 86400))
  local m=$(( (end - now) / 60 ))
  [ "$m" -lt 0 ] && m=0
  echo "$m"
}
