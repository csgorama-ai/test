#!/bin/zsh
# 2027-01-02 06:05 ONE-TIME (user 2027-01-01): end of the night of X "Investors" list cycles.
# Puts back the schedules paused for the night (loaded, NOT started - they run at their next normal time),
# removes the hourly list job and this job itself. Telegram with the list status.
L=/Volumes/Seagate/Launchers; LA=$HOME/Library/LaunchAgents; PF=$L/x_list_paused_20270101.txt
LOG=$L/logs/x_list_night_20270101.log
tg() { /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram(sys.argv[1], sys.argv[2])' "$1" "$2" 2>/dev/null; }
echo "$(date '+%Y-%m-%d %H:%M:%S') resume job fired" >> "$LOG"
launchctl unload "$LA/com.sandeep.twitter.bangles.list.hourly20270101.plist" 2>/dev/null
rm -f "$LA/com.sandeep.twitter.bangles.list.hourly20270101.plist"
n=0
if [ -f "$PF" ]; then
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    launchctl load "$p" 2>>"$LOG" && n=$((n + 1)) && echo "  loaded again: ${p:t}" >> "$LOG"
  done < "$PF"
  mv "$PF" "$PF.done"
fi
cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts && st="$(/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 x_add_to_list.py --status 2>&1 | tail -1)"
echo "$(date '+%Y-%m-%d %H:%M:%S') $n schedule(s) back on; $st" >> "$LOG"
tg "X Investors list: night cycles finished" "$n paused schedules are back on (they run at their next normal time).
List status: $st
The Campus Script starts at 06:15."
launchctl unload "$LA/com.sandeep.xlist.resume.20270102.plist" 2>/dev/null
rm -f "$LA/com.sandeep.xlist.resume.20270102.plist"
