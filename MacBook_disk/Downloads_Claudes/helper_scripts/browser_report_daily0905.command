#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
# Daily BROWSER performance report (user 2026-12-29): runs, OK, connection drops per browser (last 24 h) -> Telegram.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 5   # 2026-12-26 user: every process has a hard stop
python3 /Volumes/Seagate/Launchers/browser_report_daily.py >> /Volumes/Seagate/Launchers/logs/browser_report_daily.log 2>&1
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
