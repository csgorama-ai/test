#!/bin/zsh
# Evening Instagram run (22:30, user 2026-12-16): 6 comments per account, hard stop 00:10. Started by launchd via Terminal.
/bin/zsh /Volumes/Seagate/Launchers/scheduled_instagram.sh 5 0 20:00   # 2026-12-29 user: moved 22:10-23:40 -> 19:10-20:00 (Campus now 22:00-23:00)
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
