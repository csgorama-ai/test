#!/bin/zsh
# 2026-12-24 (user): skip while a Google-search run uses the slow mobile data (on-demand Campus Script / LinkedIn Job Search)
_f=/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag
if [ -f "$_f" ] && kill -0 "$(head -1 "$_f")" 2>/dev/null; then
  _t="$(tty)"; osascript >/dev/null 2>&1 <<APPLESCRIPT &
delay 1
tell application "Terminal"
  repeat with w in windows
    repeat with t in tabs of w
      if tty of t is "$_t" then close w
    end repeat
  end repeat
end tell
APPLESCRIPT
  exit 0
fi
# Started by launchd via Terminal every hour (at :00) (Terminal has access to the Seagate disk).
# Sends a status summary to ntfy, then closes its own Terminal window so runs do not pile up windows.
LOG=/Volumes/Seagate/Launchers/logs/half_hourly_status.log
mkdir -p /Volumes/Seagate/Launchers/logs 2>/dev/null
echo "================ $(date '+%Y-%m-%d %H:%M:%S') half-hourly status" >> "$LOG" 2>/dev/null
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 10   # 2026-12-26 user: every process has a hard stop
# 2026-12-30: safety net for the Campus rescheduling - schedules held by a Campus run whose runner is gone come back on
/usr/bin/python3 /Volumes/Seagate/Launchers/campus_reschedule.py failsafe >/dev/null 2>&1
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 /Volumes/Seagate/Launchers/half_hourly_status.py < /dev/null >> "$LOG" 2>&1
rc=$?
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
