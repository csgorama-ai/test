#!/bin/zsh
# ONE-TIME (user 2026-12-17, task 38): long Telegram "joined Telegram" cleanup in the free RCS slot, 18 Dec 13:00,
# hard stop 180 min. Started by launchd via Terminal (Terminal can read the Seagate disk). Removes its own launchd job.
/bin/zsh /Volumes/Seagate/Launchers/scheduled_telegram_cleanup.sh 180
rc=$?
launchctl unload ~/Library/LaunchAgents/com.sandeep.telegram.cleanup.long.once.plist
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
