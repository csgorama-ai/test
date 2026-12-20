#!/bin/zsh
# Telegram cleanup that VERIFIES itself (user 2026-12-18): pass -> fresh check -> next pass, until nothing is left.
#   Phase 1: "joined Telegram" chats.  Phase 2: every chat named "Deleted Account".
# Each pass starts a FRESH Firefox: after a few hours Telegram Web stopped opening chats / menus (18 Dec 18:43), a
# restart fixed it. Pass = up to 30 min of deleting; check = dry run over the whole list (counts what is left).
# Done when a check finds 0. Stuck when 2 passes in a row delete nothing while the check still finds chats ->
# ONE Telegram (failure) and stop. Stops at 05:10 (morning jobs). Log: logs/cleanup_until_done.log
#   cleanup_until_done.sh [until HHMM]   (default 0510)
cd /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
# stop at the next 05:10 (or the HHMM given) - works for a start in the evening or during the day (2026-12-19)
HM="${1:-0510}"
STOP_AT=$(python3 -c "import datetime as d,sys; h=sys.argv[1]; n=d.datetime.now(); t=n.replace(hour=int(h[:2]), minute=int(h[2:]), second=0); t = t if t > n else t + d.timedelta(days=1); print(int(t.timestamp()))" "$HM")
LOG=logs/cleanup_until_done.log
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> $LOG; }
fresh_firefox() {
  pkill -f -- "-profile $PWD/firefox_profile" 2>/dev/null; pkill -f "marionette-port 2834" 2>/dev/null; sleep 8
  python3 /Volumes/Seagate/Launchers/cleanup_caches.py --folder /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup >/dev/null 2>&1   # 2026-12-19: cache of the closed browser
}
time_up() { false; }   # 2026-12-19 user: no time limit - runs until the check finds none
fail_tg() {
  python3 -c "import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared'); from ntfy_gate import _telegram; _telegram('Telegram cleanup: FAILED', sys.argv[1])" "$1"
}
remaining() {   # $1 = extra flag ('' or --deleted-accounts): dry run over the list, prints the count
  fresh_firefox
  python3 -u cleanup_joined.py $1 --dry-run --hard-stop-minutes 25 2>/dev/null | sed -n 's/.*DONE: would delete \([0-9]*\).*/\1/p' | tail -1
}
total_all=0
for phase in "" "--deleted-accounts"; do
  name=$([ -z "$phase" ] && echo "joined Telegram" || echo "Deleted Account")
  say "=== phase: $name"
  zero_runs=0
  for pass in $(seq 1 200); do
    time_up && { say "time limit $HM - stopped; the daily 22:00 run continues"; break 2; }
    fresh_firefox
    out=$(python3 -u cleanup_joined.py $phase --hard-stop-minutes 30 2>/dev/null)
    n=$(echo "$out" | sed -n 's/.*DONE: deleted \([0-9]*\).*/\1/p' | tail -1); n=${n:-0}
    total_all=$((total_all + n))
    left=$(remaining "$phase"); left=${left:-?}
    say "$name pass $pass: deleted $n, check: $left left"
    [ "$left" = "0" ] && { say "$name: verified - none left"; break; }
    if [ "$n" -eq 0 ]; then
      zero_runs=$((zero_runs + 1))
      if [ "$zero_runs" -ge 2 ]; then
        say "$name: 2 passes deleted nothing but $left are still there - stuck"
        fail_tg "The Telegram cleanup is stuck: 2 passes in a row deleted no '$name' chats, but $left are still in the list. Nothing more is deleted tonight."
        break 2
      fi
    else
      zero_runs=0
    fi
    sleep $(( 60 + RANDOM % 60 ))
  done
done
fresh_firefox
say "finished: $total_all chats deleted in total; Firefox closed"
