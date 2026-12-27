#!/bin/bash
# Double-click: run ONLY India college faculty email scrape (colleges-first priority).
# Keeps Mac awake via the faculty launcher (caffeinate).
cd "$(dirname "$0")"
bash "./CRM/Launchers/02_India_College_Faculty_Database_Scrapers/02_Scrape_Faculty_Emails_India.sh"
status=$?
echo
read -r -p "Press Enter to close this window..." _
osascript >/dev/null 2>&1 <<'APPLESCRIPT' &
tell application "Terminal"
  if (count of windows) > 0 then
    close front window
  end if
end tell
APPLESCRIPT
exit "$status"
