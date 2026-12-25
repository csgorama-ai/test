#!/bin/zsh
# One appreciation comment a day on @soul__n__souk (designer: handmade jewellery, corporate gifts) from jain35
# (user 2026-12-24). Project /Volumes/Seagate/Claudes/Instagram_Designer_Comments. Daily 12:00, one run a day.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_designer_comment.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Designer comment (@soul__n__souk)" "/Volumes/Seagate/Claudes/shared/firefox_profile_jain35" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') designer comment"
cd /Volumes/Seagate/Claudes/Instagram_Designer_Comments || { echo "ERROR: project not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 20
caffeinate -i python3 -u -X utf8 comment_designer.py < /dev/null
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') designer comment finished, exit $rc"
exit $rc
