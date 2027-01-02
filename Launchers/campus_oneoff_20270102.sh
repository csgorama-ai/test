#!/bin/zsh
# ONE-TIME unattended Campus Script run (user 2027-01-01): Sat 2 Jan 2027 06:15, free slot 06:15-07:15
# (the launcher's hard stop is 60 min; next job is twitter.bangles.list at 07:20).
# Opens the normal on-demand launcher in Terminal (hotspot switch, searches, Step 1b, LinkedIn part, report,
# Telegram), then removes its own launchd job so it never fires again.
LABEL=com.sandeep.campus.oneoff.20270102
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG=/Volumes/Seagate/Launchers/logs/campus_oneoff.log
tg() { /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram(sys.argv[1], sys.argv[2])' "$1" "$2" 2>/dev/null; }
echo "$(date '+%Y-%m-%d %H:%M:%S') one-off job fired" >> "$LOG" 2>/dev/null
if [ "$(date +%Y-%m-%d)" != "2027-01-02" ]; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') not 2 Jan 2027 - nothing started, job removed" >> "$LOG" 2>/dev/null
else
  LAUNCHER=/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/Run_Campus_Script_OnDemand.command
  if [ -f "$LAUNCHER" ]; then
    /usr/bin/open -a Terminal "$LAUNCHER"
    echo "$(date '+%Y-%m-%d %H:%M:%S') Campus launcher opened in Terminal" >> "$LOG"
  else
    tg "⚠ Campus Script NOT run (scheduled 06:15)" "The Seagate disk is not connected - the unattended Campus run did not start."
  fi
fi
rm -f "$PLIST"
/bin/launchctl unload "$PLIST" 2>/dev/null   # last line: unloading may end this script
