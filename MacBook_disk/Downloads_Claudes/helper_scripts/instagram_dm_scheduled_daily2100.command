#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
# Instagram DM cycle (internsafar, Brave): day 1 appreciation / day 2 competition + poster, 20 colleges, hard stop 23:45.
/bin/zsh /Volumes/Seagate/Launchers/scheduled_instagram.sh 0 20 23:45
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
