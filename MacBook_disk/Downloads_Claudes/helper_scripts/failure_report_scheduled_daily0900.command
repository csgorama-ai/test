#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
# Daily report of FAILURES in scheduled jobs (last 24 h) -> ntfy. Successes are not reported.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 10   # 2026-12-26 user: every process has a hard stop
python3 /Volumes/Seagate/Launchers/daily_failure_report.py >> /Volumes/Seagate/Launchers/logs/daily_failure_report.log 2>&1
rc=$?
# Close this script's own Terminal window when it ends (user 2026-12-12: no "[Process completed]" windows left).
MYTTY="$(tty)"
osascript >/dev/null 2>&1 <<APPLESCRIPT &
delay 1
tell application "Terminal"
  repeat with w in windows
    repeat with t in tabs of w
      if tty of t is "$MYTTY" then close w
    end repeat
  end repeat
end tell
APPLESCRIPT
exit $rc
