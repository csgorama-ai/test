#!/bin/zsh
# ONE-TIME (user 2026-12-31): waits for the @bangles65 follow run (x_follow_investors.py) to end, then runs
# x_unfollow_others.py (scan of the following list + unfollow of non-investors) until 23:50, inside the same
# "everything else paused until 23:59" window. Later days: run x_unfollow_others.py --until HH:MM.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
exec >> /Volumes/Seagate/Launchers/logs/x_unfollow_after_follow_20261231.log 2>&1
echo "$(date '+%F %T') waiting for the follow run to end"
while pgrep -f x_follow_investors.py > /dev/null; do sleep 60; done
echo "$(date '+%F %T') follow run ended"
sleep 120
NOW=$(date +%s); LIMIT=$(date -j -f "%Y-%m-%d %H:%M:%S" "$(date '+%Y-%m-%d') 23:30:00" +%s)
if [ "$NOW" -ge "$LIMIT" ]; then echo "too late today, not starting"; exit 0; fi
cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts || exit 1
caffeinate -dims python3 -u x_unfollow_others.py --until 23:50 < /dev/null
echo "$(date '+%F %T') unfollow run ended"
