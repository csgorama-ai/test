#!/bin/zsh
# 2026-12-17 user: all job-application schedules paused for 17 + 18 Dec (focus on RCS). This one-time job (launchd,
# 19 Dec 00:05) loads them again, sends one Telegram, then removes its own launchd entry.
LIST=/Volumes/Seagate/Launchers/paused_job_schedules_20261217.txt
[[ "$(date '+%Y%m%d')" -lt 20261220 ]] && exit 0
for j in $(cat "$LIST"); do launchctl load ~/Library/LaunchAgents/com.sandeep.$j.plist; done
# 2026-12-19 user: Instagram + X were paused for 19 Dec too - back with the job schedules
for j in $(cat /Volumes/Seagate/Launchers/paused_other_schedules_20261219.txt 2>/dev/null); do launchctl load ~/Library/LaunchAgents/com.sandeep.$j.plist; done
n=$(launchctl list | grep -c -e com.sandeep.ats -e jobportals -e naukri -e linkedin)
cd /Volumes/Seagate/Claudes/ATS && python3 -c "
import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared')
from ntfy_gate import _telegram
_telegram('Job application schedules resumed', '$n job applications, Instagram and X are running again from today.')"
launchctl unload ~/Library/LaunchAgents/com.sandeep.resume.jobs.once.plist
