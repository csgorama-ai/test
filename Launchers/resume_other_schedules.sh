#!/bin/zsh
# 2026-12-17 user: every non-RCS schedule suspended for 17 Dec (focus on RCS). This one-time job (launchd, 18 Dec
# 00:01) loads them again, sends one Telegram, then removes its own launchd entry. The job-application schedules
# have their own resume on 19 Dec (resume_job_schedules.sh).
LIST=/Volumes/Seagate/Launchers/paused_other_schedules_20261217.txt
[[ "$(date '+%Y%m%d')" -lt 20261218 ]] && exit 0
for j in $(cat "$LIST"); do launchctl load ~/Library/LaunchAgents/com.sandeep.$j.plist; done
n=$(wc -w < "$LIST" | tr -d ' ')
cd /Volumes/Seagate/Claudes/ATS && python3 -c "
import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared')
from ntfy_gate import _telegram
_telegram('Schedules resumed', '$n schedules (Twitter, Instagram, email, Gmail, status and clean-up jobs) are running again from today. Job applications resume on 19 December.')"
launchctl unload ~/Library/LaunchAgents/com.sandeep.resume.other.once.plist
