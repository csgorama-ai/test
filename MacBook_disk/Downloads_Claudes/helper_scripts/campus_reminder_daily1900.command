#!/bin/zsh
# 2026-12-30 (user): daily 19:00 Telegram reminder - start the Campus Script any time 19:00-22:00 (dynamic rescheduling) to start the Campus Script on mobile data (by hand).
# Started by launchd via Terminal (Terminal has access to the Seagate disk); closes its own window at the end.
# No reminder when a mobile-data run is already going.
LOG=/Volumes/Seagate/Launchers/logs/campus_reminder.log
mkdir -p /Volumes/Seagate/Launchers/logs 2>/dev/null
_f=/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag
if [ -f "$_f" ] && kill -0 "$(head -1 "$_f")" 2>/dev/null; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') no reminder: a mobile-data run is already going" >> "$LOG"
else
  source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 5   # 2026-12-26 user: every process has a hard stop
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 - <<'PY' >> "$LOG" 2>&1
import sys, time
sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from ntfy_gate import _telegram
_telegram("ACTION - Campus Script on mobile data",
          "1. Turn ON the phone hotspot 'Cookie' (the script switches the Mac to it and back to Misty_5G by itself).\n"
          "2. Close any Campus Edge window.\n"
          "3. In Terminal:\n"
          "cd /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn\n"
          "./Run_Campus_Script_OnDemand.command\n"
          "Start it any time between 19:00 and 22:00: the jobs due after that wait 45 min (today only). You get a Telegram at each step.")
print(time.strftime("%Y-%m-%d %H:%M:%S"), "reminder sent")
PY
fi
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
exit 0
