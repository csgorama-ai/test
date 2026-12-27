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
# Started by launchd via Terminal every hour (Terminal has access to the Seagate disk and WhatsApp's data).
# Closes its own Terminal window afterwards so hourly runs do not pile up windows.
LOG=/Volumes/Seagate/Launchers/logs/scheduled_whatsapp_alerts.log
mkdir -p /Volumes/Seagate/Launchers/logs 2>/dev/null
echo "================ $(date '+%Y-%m-%d %H:%M:%S') scheduled WhatsApp check" >> "$LOG" 2>/dev/null
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 10   # 2026-12-26 user: every process has a hard stop
/bin/zsh "/Volumes/Seagate/Claudes/WhatsApp_New_Message_Alerts/Check_WhatsApp_New_Messages.command" < /dev/null >> "$LOG" 2>&1
rc=$?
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
