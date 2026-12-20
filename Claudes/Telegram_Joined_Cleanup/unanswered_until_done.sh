#!/bin/zsh
# Unanswered private chats (task 48, user 2026-12-19): Firefox, from the top. Passes of up to 50 min, each with a
# fresh Firefox + cache cleanup (RAM / storage). Chats already checked and kept are remembered
# (logs/unanswered_kept.txt) so later passes go further down. Ends when 2 passes in a row delete nothing.
# Log: logs/unanswered_until_done.log (one line per pass) + logs/cleanup_<time>.log (per chat).
cd /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG=logs/unanswered_until_done.log
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> $LOG; }
fresh_firefox() {
  pkill -f -- "-profile $PWD/firefox_profile" 2>/dev/null; pkill -f "marionette-port 2834" 2>/dev/null; sleep 8
  python3 /Volumes/Seagate/Launchers/cleanup_caches.py --folder "$PWD" >/dev/null 2>&1
}
zero=0; total=0
say "=== start (unanswered private chats, 1-5 from them, none from you)"
for pass in $(seq 1 200); do
  fresh_firefox
  python3 -u cleanup_joined.py --unanswered --hard-stop-minutes 50 >/dev/null 2>&1
  PL=$(ls -t logs/cleanup_2*.log | head -1)
  n=$(grep -c "deleted #" "$PL"); k=$(grep -c "KEPT" "$PL")
  total=$((total + n))
  say "pass $pass: deleted $n, kept $k (total deleted $total)"
  if [ "$n" -eq 0 ]; then
    zero=$((zero + 1)); [ "$zero" -ge 2 ] && { say "2 passes deleted nothing - done"; break; }
  else
    zero=0
  fi
  sleep $(( 30 + RANDOM % 30 ))
done
fresh_firefox
say "finished: $total deleted; Firefox closed"
