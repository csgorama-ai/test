#!/bin/zsh
# 2026-12-24 (user): skip while a Google-search run uses the slow mobile data (on-demand Campus Script / LinkedIn Job Search)
_f=/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag
if [ -f "$_f" ] && kill -0 "$(head -1 "$_f")" 2>/dev/null; then
  _t="$(tty)"; osascript >/dev/null 2>&1 <<APPLESCRIPT &
delay 1
tell application "Terminal"
  repeat with w in windows
    repeat with t in tabs of w
      if tty of t is "$_t" then close w
    end repeat
  end repeat
end tell
APPLESCRIPT
  exit 0
fi
# Hourly: send queued conclusion messages as ONE ntfy once the 30-min window is free (shared/ntfy_gate.py).
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/bin:/bin"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 10   # 2026-12-26 user: every process has a hard stop
python3 /Volumes/Seagate/Claudes/shared/ntfy_gate.py >> /Volumes/Seagate/Launchers/logs/ntfy_queue_flush.log 2>&1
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
