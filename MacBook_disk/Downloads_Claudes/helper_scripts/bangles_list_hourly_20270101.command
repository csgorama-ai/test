#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
# 2027-01-01 (user): TONIGHT ONLY - every hour at :25, add up to 25 investors to the X List "Investors".
# Runs only 1 Jan 21:00 - 2 Jan 05:59; the last cycle ends 06:05 (Campus run 06:15). Removed at 06:05 by the resume job.
now=$(date +%Y%m%d%H%M)
if [ "$now" -ge 202701012100 ] && [ "$now" -le 202701020559 ]; then
  START=$(date +%H:%M)
  if [ "$(date +%H)" = "05" ]; then END=06:05; else END=$(date -v+55M +%H:%M); fi
  /bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_list.sh "$START" "$END" 25   # 25 investors per hourly cycle
  rc=$?
else
  rc=0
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
exit $rc
