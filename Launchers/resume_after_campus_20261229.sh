#!/bin/zsh
# ONE-TIME (user 2026-12-29 19:54): the jobs due before 21:00 were paused for Sandeep's Campus run.
# At 21:00 they are loaded again; Telegram confirms. Delete after 30 Dec.
target=$(date -j -f "%Y-%m-%d %H:%M:%S" "$(date '+%Y-%m-%d') 21:00:00" +%s)
while [ "$(date +%s)" -lt "$target" ]; do sleep 30; done
cd ~/Library/LaunchAgents || exit 1
ok=""
for l in instagram.college.daily2005 whatsapp.alerts.hourly responses.every2h email.actions.twicedaily status.halfhourly ntfy.queue.hourly; do
  launchctl list | grep -q "com.sandeep.$l$" || launchctl load "com.sandeep.$l.plist"
  launchctl list | grep -q "com.sandeep.$l$" && ok="$ok $l"
done
echo "$(date '+%F %T') resumed:$ok" >> /Volumes/Seagate/Launchers/logs/resume_after_campus.log
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Schedules back on (21:00)", "The jobs paused for the Campus run are scheduled again:" + sys.argv[1].replace(" ", "\n- "))' "$ok"
