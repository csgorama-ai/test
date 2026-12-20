#!/bin/zsh
# PAIR Google Messages for the SECOND phone 8275472153 (Google account jain1001sandeep@gmail.com) - user 2026-12-16.
# Opens Google Messages for Web in Microsoft Edge with its OWN profile (internal disk, cache cleaned daily 04:00),
# separate from phone 1 (7249072620, Chrome, user_data_sms). Scan the QR with 8275472153, choose "Remember this computer".
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
PROFILE="$HOME/Downloads/Claudes/RCS_8275472153/edge_profile"
mkdir -p "$PROFILE"
cd "/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS" || { echo "Seagate disk not connected"; sleep 20; exit 1; }
# one Google Messages browser at a time (user rule: no parallel activity on the same site)
if pgrep -f "rcs_sender_mumbai_colleges.py|delete_sent_messages.py|delete_campaign_messages.py|open_messages_ui.py" >/dev/null; then
  echo "Another RCS / Google Messages window is running (one at a time). Try again when it has finished."; sleep 20; exit 1
fi
echo "================================================="
echo "  PAIR Google Messages - phone 8275472153 (Edge)"
echo "  On the phone: Google Messages > profile picture > Device pairing > QR code scanner"
echo "  Tick 'Remember this computer'. Close the Edge window when the chats show."
echo "================================================="
python3 -u open_messages_ui.py "$PROFILE" msedge
rc=$?
echo "Finished (exit $rc). This window closes in 20 seconds."
sleep 20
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
