#!/bin/bash
# Double-click in Finder: opens Terminal, runs the Mac scrape launcher, then closes.
cd "$(dirname "$0")"
bash "./00_MASTER_MAC_SCRAPE_LAUNCHER.sh"
status=$?
echo
read -r -p "Press Enter to close this window..." _
# Close this Terminal window (Mac double-click .command UX)
osascript >/dev/null 2>&1 <<'APPLESCRIPT' &
tell application "Terminal"
  if (count of windows) > 0 then
    close front window
  end if
end tell
APPLESCRIPT
exit "$status"
