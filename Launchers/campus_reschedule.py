#!/usr/bin/env python3
"""Dynamic rescheduling for the on-demand Campus Script (user 2026-12-30, option A).

When Sandeep starts the Campus Script between 19:00 and 22:00, every scheduled job due from that moment until
midnight is postponed - for that day only - by the same delay: 45 minutes, or longer when the Campus run (plus the
wait for jobs that were already running) takes longer. The order of the evening stays the same, nothing overlaps.

    campus_reschedule.py plan [--at HH:MM]   show what would be postponed (changes nothing)
    campus_reschedule.py hold                unload the jobs due from now until midnight; remember them
    campus_reschedule.py release             delay = max(45 min, time since hold); start the background runner
    campus_reschedule.py run-held            (background) at each job's new time: load its schedule again + start it
    campus_reschedule.py failsafe            put back any held schedule whose new time is long past (status job)
    campus_reschedule.py status              print the state

How a postponed job is started: `launchctl load` (its normal schedule comes back for the next days) + `launchctl
start` (the run now). Wrappers with a fixed end time (Instagram, MP replies) read Launchers/shift_next_run.txt,
written just before the start, and add the same delay to their end time (the file is used once, within 3 minutes).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

LA = Path.home() / "Library" / "LaunchAgents"
STATE = Path("/Volumes/Seagate/Launchers/campus_held_jobs.json")
MARKER = Path("/Volumes/Seagate/Launchers/shift_next_run.txt")
LOG = Path("/Volumes/Seagate/Launchers/logs/campus_reschedule.log")
MIN_DELAY_MIN = int(os.environ.get("CAMPUS_RESCHED_DELAY", "45"))   # env only for tests
ONLY = os.environ.get("CAMPUS_RESCHED_ONLY", "")                     # tests: only this label
WINDOW = ("19:00", "22:00")             # start times for which jobs are moved (user: flexibility only 19:00-24:00)
NOT_MOVED = {"com.sandeep.campus.reminder.daily1900",   # the Campus reminder itself
             "com.sandeep.keepawake.onac"}


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def loaded_labels() -> set[str]:
    out = subprocess.run(["launchctl", "list"], capture_output=True, text=True).stdout
    return {ln.split("\t")[-1].strip() for ln in out.splitlines()[1:] if "com.sandeep." in ln}


def due_entries(start: dt.datetime) -> list[dict]:
    """Jobs whose calendar time today is in [start, 24:00). One entry per job: its FIRST time in that range."""
    wd = (start.isoweekday() % 7)                          # launchd: 0 = Sunday (7 too), 1 = Monday ...
    loaded = loaded_labels()
    jobs = []
    for p in sorted(LA.glob("com.sandeep.*.plist")):
        try:
            d = plistlib.loads(p.read_bytes())
        except Exception:
            continue
        label = d.get("Label", p.stem)
        if label not in loaded or label in NOT_MOVED or "StartCalendarInterval" not in d:
            continue
        if ONLY and label != ONLY:
            continue
        ents = d["StartCalendarInterval"]
        ents = ents if isinstance(ents, list) else [ents]
        times = []
        for e in ents:
            if "Weekday" in e and int(e["Weekday"]) % 7 != wd:
                continue
            minute = int(e.get("Minute", 0))
            hours = [int(e["Hour"])] if "Hour" in e else list(range(24))     # no Hour = every hour
            for h in hours:
                t = start.replace(hour=h, minute=minute, second=0, microsecond=0)
                if t >= start.replace(second=0, microsecond=0):
                    times.append(t)
        if times:
            first = min(times)
            jobs.append({"label": label, "plist": str(p), "time": first.strftime("%H:%M"), "epoch": int(first.timestamp())})
    return sorted(jobs, key=lambda j: j["epoch"])


def in_window(t: dt.datetime) -> bool:
    return WINDOW[0] <= t.strftime("%H:%M") < WINDOW[1]


def short(label: str) -> str:
    return label.replace("com.sandeep.", "")


def save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=1))


def cmd_plan(at: str | None) -> int:
    start = dt.datetime.now()
    if at:
        h, m = map(int, at.split(":"))
        start = start.replace(hour=h, minute=m, second=0, microsecond=0)
    jobs = due_entries(start)
    print(f"Campus start {start:%H:%M} ({'inside' if in_window(start) else 'OUTSIDE'} the {WINDOW[0]}-{WINDOW[1]} window): "
          f"{len(jobs)} job(s) would move by at least {MIN_DELAY_MIN} min")
    for j in jobs:
        new = dt.datetime.fromtimestamp(j["epoch"]) + dt.timedelta(minutes=MIN_DELAY_MIN)
        print(f"  {j['time']} -> {new:%H:%M}  {short(j['label'])}")
    return 0


def cmd_hold() -> int:
    now = dt.datetime.now()
    if STATE.exists():
        log("hold: a previous hold is still open - releasing its jobs first (failsafe)")
        cmd_failsafe(force=True)
    if not in_window(now) and not ONLY:
        log(f"hold: {now:%H:%M} is outside {WINDOW[0]}-{WINDOW[1]} - nothing is moved")
        print("NONE")
        return 0
    jobs = due_entries(now)
    if not jobs:
        log("hold: nothing due until midnight")
        print("NONE")
        return 0
    for j in jobs:
        r = subprocess.run(["launchctl", "unload", j["plist"]], capture_output=True, text=True)
        j["held"] = r.returncode == 0
    save({"start": int(now.timestamp()), "date": now.strftime("%Y-%m-%d"), "jobs": jobs, "delay_min": None})
    log("hold: " + ", ".join(f"{j['time']} {short(j['label'])}" for j in jobs))
    for j in jobs:
        print(f"{j['time']} {short(j['label'])}")
    return 0


def cmd_release() -> int:
    if not STATE.exists():
        print("nothing held")
        return 0
    st = json.loads(STATE.read_text())
    waited = (time.time() - st["start"]) / 60
    delay = max(MIN_DELAY_MIN, int(waited + 0.999))
    st["delay_min"] = delay
    for j in st["jobs"]:
        j["new_epoch"] = j["epoch"] + delay * 60
        j["new"] = dt.datetime.fromtimestamp(j["new_epoch"]).strftime("%H:%M")
    save(st)
    log(f"release: delay {delay} min - " + ", ".join(f"{j['time']}->{j['new']} {short(j['label'])}" for j in st["jobs"]))
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "run-held"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"DELAY {delay}")
    for j in st["jobs"]:
        print(f"{j['time']} -> {j['new']}  {short(j['label'])}")
    return 0


def put_back(j: dict, start_now: bool, delay: int, day: str) -> None:
    if start_now:
        MARKER.write_text(f"{delay} {day} {int(time.time())}\n")
    subprocess.run(["launchctl", "load", j["plist"]], capture_output=True)
    if start_now:
        subprocess.run(["launchctl", "start", j["label"]], capture_output=True)
    j["done"] = True
    log(f"{'started' if start_now else 'schedule back on (not started)'}: {short(j['label'])} "
        f"(was {j['time']}{', now ' + j['new'] if start_now else ''})")


def cmd_run_held() -> int:
    st = json.loads(STATE.read_text())
    delay, day = st["delay_min"], st["date"]
    try:
        while True:
            todo = [j for j in st["jobs"] if not j.get("done")]
            if not todo:
                break
            j = min(todo, key=lambda x: x["new_epoch"])
            wait = j["new_epoch"] - time.time()
            if wait > 0:
                time.sleep(min(wait, 30))
                continue
            put_back(j, start_now=True, delay=delay, day=day)
            save(st)
            time.sleep(5)
    finally:
        if all(j.get("done") for j in st["jobs"]):
            STATE.unlink(missing_ok=True)
            log("all postponed jobs started - schedules normal again")
    return 0


def cmd_failsafe(force: bool = False) -> int:
    """Called by the half-hourly status job: a hold whose runner is gone must not leave schedules switched off."""
    if not STATE.exists():
        return 0
    st = json.loads(STATE.read_text())
    runner = subprocess.run(["pgrep", "-f", "campus_reschedule.py run-held"], capture_output=True).returncode == 0
    campus = subprocess.run(["pgrep", "-f", "Run_Campus_Script_OnDemand"], capture_output=True).returncode == 0
    old = time.time() - st["start"] > 6 * 3600
    if not force and (runner or (campus and not old)):
        return 0
    for j in st["jobs"]:
        if not j.get("done"):
            put_back(j, start_now=False, delay=0, day=st["date"])
    STATE.unlink(missing_ok=True)
    log("failsafe: held schedules put back (runner / Campus Script not running)")
    return 0


def cmd_status() -> int:
    print(STATE.read_text() if STATE.exists() else "nothing held")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    at = a[a.index("--at") + 1] if "--at" in a else None
    sys.exit({"plan": lambda: cmd_plan(at), "hold": cmd_hold, "release": cmd_release, "run-held": cmd_run_held,
              "failsafe": cmd_failsafe, "status": cmd_status}.get(a[0], cmd_status)())
