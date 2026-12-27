#!/bin/zsh
# Starts the RCS watchdog loop (user 2026-12-17). Terminal has access to the Seagate disk; background jobs do not.
# Use after a Mac restart while a long run is planned (keep-running files in /Volumes/Seagate/Launchers/rcs_keep_running).
nohup /bin/zsh /Volumes/Seagate/Launchers/rcs_watchdog.sh --loop >/dev/null 2>&1 &
sleep 2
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
