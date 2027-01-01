#!/bin/zsh
# ONE-TIME (user 2026-12-31 ~11:55): "pause everything else for today" - every scheduled job due from now until
# 23:59 is paused; the @bangles65 follow run (x_follow_investors.py) runs; at 23:59 all schedules come back on
# (Telegram). Delete after 1 Jan.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOGF=/Volumes/Seagate/Launchers/logs/x_follow_day_20261231.log
exec >> "$LOGF" 2>&1
PAUSED=/Volumes/Seagate/Launchers/x_follow_paused_20261231.txt
UNTIL=$(date -j -f "%Y-%m-%d %H:%M:%S" "$(date '+%Y-%m-%d') 23:59:00" +%s)
echo "================ $(date '+%F %T') follow day: everything paused until 23:59"
/usr/bin/python3 - "$(date +%s)" "$UNTIL" "$PAUSED" <<'PY'
import plistlib, subprocess, sys, datetime as dt
from pathlib import Path
start, until, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
keep = {"com.sandeep.keepawake.onac"}
loaded = {l.split("\t")[-1] for l in subprocess.run(["launchctl", "list"], capture_output=True, text=True).stdout.splitlines()}
paused = []
for p in sorted((Path.home() / "Library/LaunchAgents").glob("com.sandeep.*.plist")):
    try:
        d = plistlib.loads(p.read_bytes())
    except Exception:
        continue
    lab = d.get("Label", p.stem)
    if lab not in loaded or lab in keep or "StartCalendarInterval" not in d:
        continue
    ents = d["StartCalendarInterval"]; ents = ents if isinstance(ents, list) else [ents]
    t, hit = dt.datetime.fromtimestamp(start).replace(second=0, microsecond=0), False
    while t.timestamp() <= until and not hit:
        for e in ents:
            if ("Weekday" not in e or int(e["Weekday"]) % 7 == t.isoweekday() % 7) and \
               ("Hour" not in e or int(e["Hour"]) == t.hour) and int(e.get("Minute", 0)) == t.minute:
                hit = True; break
        t += dt.timedelta(minutes=1)
    if hit:
        subprocess.run(["launchctl", "unload", str(p)], capture_output=True)
        paused.append(str(p))
Path(out).write_text("\n".join(paused) + "\n")
print("paused:", ", ".join(Path(x).stem.replace("com.sandeep.", "") for x in paused))
PY
cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts || exit 1
caffeinate -dims python3 -u x_follow_investors.py --until 23:50 < /dev/null
echo "$(date '+%F %T') follow run ended"
while [ "$(date +%s)" -lt "$UNTIL" ]; do sleep 60; done
while read -r p; do [ -n "$p" ] && launchctl load "$p" 2>/dev/null; done < "$PAUSED"
n=$(grep -c . "$PAUSED")
echo "$(date '+%F %T') schedules back on ($n)"
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Schedules back on", "The pause for the X follow day is over: all " + sys.argv[1] + " paused schedules are on again (from 1 Jan, normal times).")' "$n"
rm -f "$PAUSED"
