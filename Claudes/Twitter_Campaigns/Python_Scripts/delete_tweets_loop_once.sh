#!/bin/zsh
# ONE-TIME helper (user 2026-12-17, task 36): run delete_tweets_once.py --live pass after pass until a pass deletes
# nothing, X shows a block (STOP), or 05:30 (the 06:00 InternSafar tweet run needs the same Firefox). 60-120 s between
# passes. Closes the campaign Firefox at the end. Log: Twitter_Campaigns/logs/delete_tweets_loop_once.log
cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG=../logs/delete_tweets_loop_once.log
total=0
for pass in $(seq 1 60); do
  [ "$(date +%H%M)" -ge 0530 ] && [ "$(date +%H%M)" -lt 0700 ] && { echo "$(date '+%H:%M') 05:30 - stopped for the 06:00 tweet run" >> $LOG; break; }
  pgrep -f "run_other_states_campaign.py|run_state_campaign.py|scheduled_twitter.sh" >/dev/null && { echo "$(date '+%H:%M') a Twitter job is running - stopped" >> $LOG; break; }
  out=$(python3 -u delete_tweets_once.py --live --hard-stop-minutes 20 2>/dev/null)
  n=$(echo "$out" | sed -n 's/^Deleted \([0-9]*\),.*/\1/p'); n=${n:-0}
  total=$((total + n))
  echo "$(date '+%H:%M') pass $pass: deleted $n (total $total)" >> $LOG
  echo "$out" | grep -q "^\[STOP\]" && { echo "$(date '+%H:%M') X block - stopped (wait 45 min before any retry)" >> $LOG; break; }
  [ "$n" -eq 0 ] && { echo "$(date '+%H:%M') nothing left to delete - done" >> $LOG; break; }
  sleep $(( 60 + RANDOM % 61 ))
done
pkill -f -- "-profile /Volumes/Seagate/Claudes/Twitter_Campaigns/firefox_profile"
echo "$(date '+%H:%M') finished: $total deleted in this loop; campaign Firefox closed" >> $LOG
