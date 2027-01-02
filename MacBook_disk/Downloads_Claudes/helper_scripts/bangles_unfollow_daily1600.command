#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
# 2027-01-01 user: TODAY ONLY this cycle runs at 17:15 instead (Campus run) - see bangles_unfollow_once_20270101.command
[ "$(date +%Y%m%d)" = "20270101" ] && exit 0
/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_unfollow.sh 16:15 17:05 25   # 2026-12-31 user: cycle 2 of 2 (25 + 25 = 50 a day), below @AAPKarnataka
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
