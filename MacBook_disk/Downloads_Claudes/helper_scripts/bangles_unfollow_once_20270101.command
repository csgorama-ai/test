#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
[ "$(date +%Y%m%d)" = "20270101" ] || exit 0
/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_unfollow.sh 16:45 17:35 25   # 2027-01-01 user: ONE-TIME, cycle 2 at 16:45 (after the Campus run)
rc=$?
launchctl unload ~/Library/LaunchAgents/com.sandeep.twitter.bangles.unfollow.once20270101.plist 2>/dev/null; mv ~/Library/LaunchAgents/com.sandeep.twitter.bangles.unfollow.once20270101.plist ~/Library/LaunchAgents/_disabled/ 2>/dev/null   # one-time: removes itself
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
