#!/bin/zsh
# WEEKLY (Sunday 12:20): one comment per account on the 12 accounts in weekly_accounts.txt, from jain35
# (user 2026-12-24). Project /Volumes/Seagate/Claudes/Instagram_Designer_Comments (comment_weekly.py).
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_weekly_instagram_comments.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Weekly Instagram comments (12 accounts)" "/Volumes/Seagate/Claudes/shared/firefox_profile_jain35" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') weekly Instagram comments"
cd /Volumes/Seagate/Claudes/Instagram_Designer_Comments || { echo "ERROR: project not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 90
caffeinate -i python3 -u -X utf8 comment_weekly.py < /dev/null
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') weekly Instagram comments finished, exit $rc"
exit $rc
