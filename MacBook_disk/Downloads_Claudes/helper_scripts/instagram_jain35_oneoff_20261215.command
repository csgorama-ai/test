#!/bin/zsh
# One-time (15 Dec 22:15). Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
/bin/zsh /Volumes/Seagate/Launchers/oneoff_instagram_jain35_20261215.sh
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
