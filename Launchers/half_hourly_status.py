#!/usr/bin/env python3
"""Hourly status push to ntfy (topic from ATS/config/settings.json, via shared.common.notify).

Started by launchd every hour (at :00) through half_hourly_status.command (Terminal can read the Seagate disk).
Reports:
  - applications today per channel (Workday DB, Breezy / Teamtailor / Zoho / Manatal result files)
  - which automations are running right now
  - the current work note kept in /Volumes/Seagate/Launchers/status_note.txt
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ATS = Path("/Volumes/Seagate/Claudes/ATS")
NOTE = Path("/Volumes/Seagate/Launchers/status_note.txt")
sys.path.insert(0, str(ATS))
from shared import common as C  # noqa: E402

TODAY = dt.date.today().isoformat()

# guest-form ATS: one jsonl result file each (one line per attempt, "status" + "finished")
RESULT_FILES = {
    "Breezy HR": ATS / "BreezyHR/data/apply_results.jsonl",
    "Teamtailor": ATS / "Teamtailor/data/apply_results.jsonl",
    "Manatal": ATS / "Manatal/data/apply_results.jsonl",
    "Zoho Recruit": ATS / "ZohoRecruit/data/apply_results.jsonl",
}

# process command-line fragment -> friendly name
RUNNING = {
    "apply_workday_jobs.py": "ATS Workday apply",
    "apply_breezy_job.py": "Breezy HR apply",
    "apply_teamtailor_job.py": "Teamtailor apply",
    "apply_manatal_job.py": "Manatal apply",
    "apply_zoho_job.py": "Zoho apply",
    "scheduled_ats_pull.sh": "ATS daily job pull",
    "scheduled_naukri.sh": "Naukri",
    "run_double_prove_cycles.sh": "LinkedIn Easy Apply",
    "scheduled_twitter.sh": "Twitter",
}


def workday_today() -> str:
    try:
        con = sqlite3.connect(f"file:{ATS / 'data/ats_workday.db'}?mode=ro", uri=True, timeout=10)
        rows = con.execute(
            "select status, count(*) from workday_jobs where status_at like ? group by status", (TODAY + "%",)
        ).fetchall()
        total = con.execute("select count(*) from workday_jobs where status='applied'").fetchone()[0]
        con.close()
    except Exception as e:
        return f"Workday: (db not readable: {type(e).__name__})"
    d = dict(rows)
    return (f"Workday: {d.get('applied', 0)} applied today (total {total}), "
            f"{d.get('needs_review', 0)} review, {d.get('failed', 0)} failed")


def jsonl_today(name: str, path: Path) -> str | None:
    if not path.exists():
        return None
    counts: dict[str, int] = {}
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if not r.get("live"):
            continue
        st = r.get("status", "?")
        if st == "applied":
            total += 1
        if str(r.get("finished", "")).startswith(TODAY):
            counts[st] = counts.get(st, 0) + 1
    return (f"{name}: {counts.get('applied', 0)} applied today (total {total}), "
            f"{counts.get('needs_review', 0)} review, {counts.get('skipped', 0)} skipped, "
            f"{counts.get('failed', 0)} failed")


def running_now() -> str:
    try:
        ps = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return "?"
    names = sorted({v for k, v in RUNNING.items() if k in ps})
    return ", ".join(names) if names else "nothing (idle)"


def main() -> int:
    lines = [workday_today()]
    for name, path in RESULT_FILES.items():
        s = jsonl_today(name, path)
        if s:
            lines.append(s)
    lines.append(f"Running now: {running_now()}")
    if NOTE.exists():
        note = NOTE.read_text(encoding="utf-8", errors="replace").strip()
        if note:
            lines.append(f"Current work: {note}")
    msg = "\n".join(lines)
    print(msg)
    # priority low: no email fallback spam if ntfy is rate-limited (title has no 'progress' word)
    ok = C.notify(f"Status {dt.datetime.now():%H:%M}", msg, tags="clipboard", priority="low")
    print("ntfy sent" if ok else "ntfy NOT sent")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
