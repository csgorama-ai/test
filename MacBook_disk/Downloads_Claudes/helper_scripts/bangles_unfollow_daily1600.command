#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_unfollow.sh 16:00 16:50 25   # 2026-12-31 user: cycle 2 of 2 (25 + 25 = 50 a day), below @AAPKarnataka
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
