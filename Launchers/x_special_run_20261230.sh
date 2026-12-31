#!/bin/zsh
# ONE-TIME (user 2026-12-30 22:2x): 8 hours for the @bangles65 special run (1 like per keyword, keywords 1-100).
# 1. Pause every scheduled job due in the next 8 hours (except the Pumble digest: no browser, Pumble only).
#    The jobs still held by tonight's Campus run stay held too.
# 2. Run Twitter_Campaigns/Python_Scripts/x_investor_likes_special.py (likes only, breaks, stops on any X warning).
# 3. When the 8 hours are over (or the run ends later): all schedules back on; the 03:55-08:25 Instagram run is
#    started for its remaining time. Telegram at the end. Delete after 31 Dec.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOGF=/Volumes/Seagate/Launchers/logs/x_special_run_20261230.log
exec >> "$LOGF" 2>&1
LA=~/Library/LaunchAgents
START=$(date +%s); UNTIL=$((START + 8 * 3600))
PAUSED=/Volumes/Seagate/Launchers/x_special_paused_20261230.txt
echo "================ $(date '+%F %T') X special run: 8 h window until $(date -r $UNTIL '+%H:%M')"
/usr/bin/python3 - "$START" "$UNTIL" "$PAUSED" <<'PY'
import plistlib, subprocess, sys, datetime as dt
from pathlib import Path
start, until, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
keep = {"com.sandeep.pumble.digest.daily0545", "com.sandeep.keepawake.onac"}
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
    hit = False
    t = dt.datetime.fromtimestamp(start).replace(second=0, microsecond=0)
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
caffeinate -dims python3 -u x_investor_likes_special.py --from 1 --to 100 < /dev/null
echo "$(date '+%F %T') special run ended"
while [ "$(date +%s)" -lt "$UNTIL" ]; do sleep 60; done
# schedules back on (this run's pauses + the jobs tonight's Campus run still held)
while read -r p; do [ -n "$p" ] && launchctl load "$p" 2>/dev/null; done < "$PAUSED"
/usr/bin/python3 /Volumes/Seagate/Launchers/campus_reschedule.py failsafe >/dev/null 2>&1
[ -f /Volumes/Seagate/Launchers/campus_held_jobs.json ] && /usr/bin/python3 - <<'PY'
import json, subprocess
s = json.load(open("/Volumes/Seagate/Launchers/campus_held_jobs.json"))
for j in s["jobs"]:
    subprocess.run(["launchctl", "load", j["plist"]], capture_output=True)
PY
rm -f /Volumes/Seagate/Launchers/campus_held_jobs.json
n=$(grep -c . "$PAUSED")
started=""
if [ "$(date +%H%M)" -lt 0725 ] && launchctl list | grep -q "com.sandeep.instagram.college.daily1915$"; then
  launchctl start com.sandeep.instagram.college.daily1915 && started="Instagram night run 2 started now (until 08:25)."
fi
echo "$(date '+%F %T') schedules back on ($n paused + Campus-held). $started"
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Schedules back on", "The 8-hour pause for the X special run is over: all " + sys.argv[1] + " paused schedules are on again. " + sys.argv[2])' "$n" "$started"
rm -f "$PAUSED"
