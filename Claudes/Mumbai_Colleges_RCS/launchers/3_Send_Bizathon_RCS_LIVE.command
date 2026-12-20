#!/bin/zsh
# LIVE - Bizathon RCS to India college contacts (300 per cycle, 60-150 s apart) - Mumbai_Colleges_RCS (Mac port 2026-12-14). Sender phone 7249072620, Google Messages for Web in Chrome.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
cd "/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS" || { echo "Seagate disk not connected"; sleep 20; exit 1; }
if pgrep -f "rcs_sender_mumbai_colleges.py|delete_sent_messages.py|delete_campaign_messages.py|open_messages_ui.py" >/dev/null; then
  echo "Another RCS window is already running (one browser on this profile at a time). Exiting."; sleep 20; exit 1
fi
echo "================================================="
echo "  LIVE - Bizathon RCS to India college contacts (300 per cycle, 60-150 s apart)"
echo "================================================="
caffeinate -i python3 -u rcs_sender_mumbai_colleges.py --live
rc=$?
echo "Finished (exit $rc). This window closes in 20 seconds."
sleep 20
# Close this script's own Terminal window (user 2026-12-12: no "[Process completed]" windows left).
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
