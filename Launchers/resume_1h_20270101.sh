#!/bin/zsh
# ONE-TIME (user 2027-01-01 18:40): jobs paused for 1 hour (focus: Campus run + X list) are loaded again at 19:45.
sleep $(( $(date -j -f "%Y-%m-%d %H:%M" "2027-01-01 19:45" +%s) - $(date +%s) ))
while read -r l; do [ -n "$l" ] && launchctl load ~/Library/LaunchAgents/com.sandeep.$l.plist 2>/dev/null; done < /Volumes/Seagate/Launchers/paused_1h_20270101.txt
echo "$(date '+%F %T') resumed: $(tr '\n' ' ' < /Volumes/Seagate/Launchers/paused_1h_20270101.txt)" >> /Volumes/Seagate/Launchers/logs/resume_1h_20270101.log
mv /Volumes/Seagate/Launchers/paused_1h_20270101.txt /Volumes/Seagate/Launchers/paused_1h_20270101.txt.done
