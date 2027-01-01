#!/usr/bin/env bash
# GPT Guru Instagram campaign - one run on the VPS (port of the Mac's Launchers/scheduled_instagram.sh).
#   bash run_gptguru.sh <comments per account> <end HH:MM>        e.g.  bash run_gptguru.sh 5 10:00
# 1. @placementhubofficial comments for the FIRST HALF of the time (Firefox profile firefox_profiles/<handle>)
# 2. 90 s pause, then @internsafar2026 comments until the end time (its own Firefox profile)
# Both share campaigns/gpt_guru_2027/data/college_comments.db, so no college is commented twice.
# Human speed is enforced in the Python code (60-150 s between comments, 6-15 s between page loads).
# An Instagram block stops the run (exit 2) and every run for 45 min (shared/ig_block_state.json).
# One email per run (summary); errors are emailed by the Python suite too.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; IG="$(dirname "$HERE")"; CLAUDES="$(dirname "$IG")"
set -a; . "$HERE/vps.env"; set +a
COMMENTS_EACH="${1:-5}"; END_HHMM="${2:-}"
[ -n "$END_HHMM" ] || { echo "usage: $0 <comments each> <end HH:MM>"; exit 2; }
PY="$CLAUDES/venv/bin/python"
DB="$IG/campaigns/gpt_guru_2027/data/college_comments.db"
LOG_DIR="$IG/logs_and_reports/linux"; mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/run_$(date +%Y%m%d_%H%M).log"
exec >> "$LOG" 2>&1
mail() { "$PY" "$CLAUDES/shared/ntfy_notifier.py" "$1" "$2" >/dev/null 2>&1 || echo "(email not sent)"; }

# one run at a time (a cron run that overlaps the previous one is skipped)
exec 9>"$CLAUDES/shared/ig_run.lock"
flock -n 9 || { echo "$(date '+%F %T') another Instagram run is active - skipped"; exit 0; }

end=$(date -d "today $END_HHMM" +%s); [ "$end" -le "$(date +%s)" ] && end=$((end + 86400))
echo "================ $(date '+%F %T') GPT Guru: $COMMENTS_EACH comments per account, end $END_HHMM"

# virtual screen for Firefox (unless IG_HEADLESS=1)
if [ "${IG_HEADLESS:-0}" != 1 ] && [ -z "${DISPLAY:-}" ]; then
  Xvfb :99 -screen 0 1366x900x24 -nolisten tcp >/dev/null 2>&1 & XVFB=$!; export DISPLAY=:99; sleep 2
  trap 'kill $XVFB 2>/dev/null' EXIT
fi

count() { sqlite3 "$DB" "select count(*) from college_comments" 2>/dev/null || echo 0; }

step() {   # $1 lane (brave|edge)  $2 handle  $3 port  $4 stop epoch  -> exit code (8 = its time is up)
  local lane=$1 handle=$2 port=$3 stop_at=$4 tries=0 rc left out mark
  local profile="$IG/firefox_profiles/$handle"
  while :; do
    left=$(( stop_at - $(date +%s) ))
    [ "$left" -lt 600 ] && { echo "$(date +%T) less than 10 min left for @$handle - skipped"; return 9; }
    echo "$(date +%T) START @$handle (max $COMMENTS_EACH, ${left}s)"
    mark=$(wc -c < "$LOG")
    ( cd "$IG/src" && COLLEGE_BROWSER=$lane IG_EXPECT_HANDLE=$handle \
        COLLEGE_RUN_SETTINGS=$([ "$lane" = edge ] && echo run_settings_edge_competition.json || echo run_settings.json) \
        timeout --signal=TERM --kill-after=30 "$left" "$PY" -u -X utf8 college_suite.py --max "$COMMENTS_EACH" < /dev/null )
    rc=$?
    pkill -f -- "-profile $profile" 2>/dev/null; pkill -f "geckodriver.*--marionette-port $port" 2>/dev/null
    [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ] && { echo "$(date +%T) time up for @$handle - stopped"; return 8; }
    echo "$(date +%T) END @$handle exit $rc"
    out="$(tail -c +$((mark + 1)) "$LOG")"
    if [ "$rc" -eq 0 ] && grep -q "College comments task error" <<<"$out"; then
      rc=1
      if grep -qE "invalid session id|session deleted|browser has closed the connection|no such window|Failed to decode response|connection refused" <<<"$out" \
         && [ "$tries" -lt 2 ] && [ $(( stop_at - $(date +%s) )) -ge 600 ]; then
        tries=$((tries + 1)); echo "$(date +%T) lost the browser - restart $tries of 2 in 30-60 s"
        sleep $(( RANDOM % 31 + 30 )); continue
      fi
    fi
    return $rc
  done
}
status() { case "$1" in 0) echo OK;; 1) echo "FAILED (error, see the log)";; 2) echo "STOPPED (Instagram block, 45 min pause)";;
  3) echo "not run (block cool-down still active)";; 8) echo "OK (its time was used up)";; 9) echo "SKIPPED (not enough time)";;
  "") echo "not run";; *) echo "exit $1";; esac; }

c0=$(count)
half=$(( $(date +%s) + (end - $(date +%s) - 90) / 2 ))
step brave "$IG_HANDLE_PLACEMENTHUB" "$IG_PORT_PLACEMENTHUB" "$half"; rc1=$?
c1=$(count); rc2=""
if [ "$rc1" -ne 2 ] && [ "$rc1" -ne 3 ]; then
  sleep 90
  step edge "$IG_HANDLE_INTERNSAFAR" "$IG_PORT_INTERNSAFAR" "$end"; rc2=$?
fi
c2=$(count)
msg="@$IG_HANDLE_PLACEMENTHUB: $((c1 - c0)) comments - $(status $rc1)
@$IG_HANDLE_INTERNSAFAR: $((c2 - c1)) comments - $( [ -z "$rc2" ] && echo "not run (block)" || status $rc2 )
Total comments in the campaign: $c2. Log: $LOG"
echo "$(date '+%F %T') DONE. $msg"
mail "Instagram GPT Guru: $((c2 - c0)) comments ($(date +%H:%M))" "$msg"
exit 0
