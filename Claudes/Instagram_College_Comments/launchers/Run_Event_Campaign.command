#!/bin/zsh
# Double-click: Instagram event campaign (PlacementHub account jain35, Firefox).
# 1. Copy event_campaigns/EVENT_TEMPLATE.json to event_campaigns/<name>.json and edit it (city, event text, tags, link, stop time).
# 2. Double-click this file, pick the event file, read the two sample comments, type yes.
# It runs on its own (human speed), stops at the stop time, and sends one Telegram message at the end.
cd "$(dirname "$0")/.." || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
events=(${(f)"$(ls -t event_campaigns/*.json | grep -v EVENT_TEMPLATE)"})
if [ ${#events[@]} -eq 0 ]; then
  echo "No event file yet. Copy event_campaigns/EVENT_TEMPLATE.json to event_campaigns/<name>.json and edit it."
  read -r "?Press Enter to close..." _; exit 1
fi
echo "Event files (newest first):"
i=1; for e in "${events[@]}"; do echo "  $i) ${e:t}"; i=$((i+1)); done
read -r "?Number of the event to run [1]: " n
n=${n:-1}
ev="${events[$n]}"
[ -z "$ev" ] && { echo "No such number."; read -r "?Press Enter to close..." _; exit 1; }
python3 -u -X utf8 src/run_event_campaign.py "$ev"
rc=$?
echo ""
echo "Event campaign finished (exit $rc). This window closes in 2 minutes (or press Enter)."
read -r -t 120 _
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
