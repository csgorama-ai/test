#!/bin/zsh
# "Deleted Account" cleanup in Edge, restarted every hour (user 2026-12-19: free the RAM): each pass runs up to
# 55 min, then Edge is closed and started fresh. Ends when 2 passes in a row delete nothing (none left), or at the
# next 05:10 (morning jobs). One Telegram only if it stops because every attempt fails.
# Log: logs/edge_until_done.log (one line per pass) + logs/edge_deleted_<time>.log (per chat).
cd /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG=logs/edge_until_done.log
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> $LOG; }
STOP_AT=$(python3 -c "import datetime as d; n=d.datetime.now(); t=n.replace(hour=5, minute=10, second=0); t = t if t > n else t + d.timedelta(days=1); print(int(t.timestamp()))")
close_edge() {
  pkill -f -- "--user-data-dir=$PWD/edge_profile" 2>/dev/null; sleep 8
  # 2026-12-19 user: clean the browser cache while Edge is closed (logins / IndexedDB are kept)
  python3 /Volumes/Seagate/Launchers/cleanup_caches.py --folder /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup >/dev/null 2>&1
}
zero=0; stuck=0; total=0
for pass in $(seq 1 200); do
  # 2026-12-19 user: no time limit - runs as long as there is work (ends at 2 empty passes)
  close_edge
  python3 -u delete_deleted_accounts_edge.py --hard-stop-minutes 55 >/dev/null 2>&1
  # 2026-12-19: counts come from the pass's own per-chat log, not its last line (a crash once looked like "0 left")
  PL=$(ls -t logs/edge_deleted_*.log | head -1)
  n=$(grep -c "deleted #" "$PL"); f=$(grep -c -e "no 'Delete Chat'" -e "no confirm" -e "failed (peer" "$PL")
  fnd=$(sed -n 's/.*DONE: deleted [0-9]*, failed [0-9]*, found \([0-9]*\).*/\1/p' "$PL" | tail -1)
  ended=$(grep -c -e "ERROR" "$PL")
  total=$((total + n))
  say "pass $pass: deleted $n, failed $f, found ${fnd:-?}$( [ "$ended" -gt 0 ] && echo ', ended early (error)') (total $total)"
  if [ "${fnd:-x}" = "0" ]; then                       # a complete pass that found no Deleted Account chat
    zero=$((zero + 1))
    [ "$zero" -ge 2 ] && { say "none left - done (2 complete passes found none)"; break; }
  elif [ "$n" -eq 0 ] && [ "${fnd:-0}" != "0" ] && [ "$f" -ge "${fnd:-0}" ]; then
    stuck=$((stuck + 1))
    if [ "$stuck" -ge 3 ]; then
      python3 -c "import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared'); from ntfy_gate import _telegram; _telegram('Telegram Deleted Account cleanup: FAILED', 'Three passes in Edge found Deleted Account chats but could not delete any ($f failed in the last pass). Stopped.')"
      say "stuck - 3 passes found chats but deleted none - Telegram sent"; break
    fi
  else
    zero=0; stuck=0
  fi
  sleep $(( 30 + RANDOM % 30 ))
done
close_edge
say "finished: $total deleted; Edge closed"
