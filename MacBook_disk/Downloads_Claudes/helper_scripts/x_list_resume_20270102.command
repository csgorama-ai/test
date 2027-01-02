#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
[ "$(date +%Y%m%d)" = "20270102" ] && /bin/zsh /Volumes/Seagate/Launchers/x_list_resume_20270102.sh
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
