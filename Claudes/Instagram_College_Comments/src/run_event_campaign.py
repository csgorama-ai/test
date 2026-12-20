"""Event campaign on Instagram (user, 2026-12-12): comment on the latest post of every college in one city, inviting
students and faculty to an event. Each comment = an AI opening about that college's post (DeepSeek) + the fixed
event block from the event file (venue, date, artists, @tags, link).

    python3 run_event_campaign.py event_campaigns/<event>.json          # shows 2 sample comments, asks, then runs
    python3 run_event_campaign.py event_campaigns/<event>.json --yes    # no question (e.g. scheduled)
    python3 run_event_campaign.py event_campaigns/<event>.json --preview-only

What it does, so no one has to watch it:
  1. Builds campaigns/<id>/ (own campaign.json + own comments DB + logs) and the city's college list from
     college_instagram_handles.csv (district = city, state = state; handles in event_campaigns/wrong_handles.txt
     are never used). The regular college campaign is not touched.
  2. Posts at human speed (college_suite.py pacing: like, follow, comment, 60-150 s apart).
  3. Restarts after a page error (up to 5 runs), never comments twice on a college, stops at "stop_at" (HH:MM).
  4. While it runs, the scheduled jobs are not run (their scripts check for this runner); they run normally again
     from the next scheduled time.
  5. Sends one Telegram message at the end: comments posted, colleges skipped, the list.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
PROJ = SRC.parent
HANDLES_CSV = PROJ / "college_instagram_handles.csv"
WRONG = PROJ / "event_campaigns" / "wrong_handles.txt"
RUN_SETTINGS = PROJ / "config" / "run_settings_event.json"
PY = sys.executable
FIREFOX_PROFILE = "/Volumes/Seagate/Claudes/shared/firefox_profile_jain35"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def norm(h: str) -> str:
    return (h or "").strip().lstrip("@").rstrip("/").split("/")[-1].lower()


def prepare(ev: dict) -> Path:
    camp = PROJ / "campaigns" / ev["id"]
    (camp / "data").mkdir(parents=True, exist_ok=True)
    (camp / "logs_and_reports").mkdir(exist_ok=True)
    wrong = {norm(l.split("#")[0]) for l in WRONG.read_text(encoding="utf-8").splitlines() if l.split("#")[0].strip()} \
        if WRONG.exists() else set()
    rows = list(csv.DictReader(open(HANDLES_CSV, encoding="utf-8-sig")))
    city, state = ev["city"].strip().lower(), (ev.get("state") or "").strip().lower()
    pick = [r for r in rows if r.get("district", "").strip().lower() == city
            and (not state or r.get("state", "").strip().lower() == state)
            and norm(r.get("instagram_handle")) not in wrong]
    out_csv = camp / "data" / f"{city.replace(' ', '_')}_colleges.csv"
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(pick)
    cj = camp / "campaign.json"
    old = json.loads(cj.read_text(encoding="utf-8")) if cj.exists() else {}
    campaign = {
        **old,
        "id": ev["id"], "name": ev["name"], "brand": "PlacementHub", "mode": "event", "shuffle": False,
        "recomment_days": 36500, "input_csv": str(out_csv.relative_to(PROJ)),
        "comments_per_run": int(ev.get("comments", 30)), "daily_increase": 0,
        "comments_per_run_max": max(int(ev.get("comments", 30)), 30), "primary_handles_only": True,
        "min_match_score": float(ev.get("min_match_score", 0.7)),
        "footer": ev["event_block"],
        "event_prompt": {"event": ev.get("bridge_hint", "a special event in the city today that their students and "
                                                           "faculty are invited to (say only that; the details follow)"),
                         "forbidden_words": ev.get("forbidden_words", [])},
        "fallbacks": ev.get("fallbacks", []),
    }
    campaign.setdefault("last_run_date", "")
    cj.write_text(json.dumps(campaign, indent=2, ensure_ascii=False), encoding="utf-8")
    RUN_SETTINGS.write_text(json.dumps({"campaign_dir": str(camp.relative_to(PROJ))}, indent=2), encoding="utf-8")
    log(f"campaign folder: {camp}")
    log(f"{len(pick)} {ev['city']} college accounts in the list (wrong handles removed: {len(wrong)})")
    return camp


def preview(camp: Path) -> None:
    """Two sample comments for real captions of colleges in this city (from earlier campaigns), nothing posted."""
    captions = []
    handles = {norm(r["instagram_handle"]) for r in csv.DictReader(open(next((camp / 'data').glob('*_colleges.csv')), encoding='utf-8'))}
    for db in (PROJ / "data" / "college_comments.db", PROJ / "campaigns" / "placementhub_bcc_2026" / "data" / "college_comments.db"):
        try:
            for h, cap in sqlite3.connect(db).execute("select handle, post_caption from college_comments where length(post_caption) > 60"):
                if norm(h) in handles and len(captions) < 2:
                    captions.append(cap[:600])
        except Exception:
            pass
    while len(captions) < 2:
        captions.append(["Every big idea starts with a spark. At our E-Cell, ideas turn into innovation. #entrepreneurship",
                         "Admissions open for 2026-27. Register now!"][len(captions)])
    code = ("import sys, college_prompts as P\n"
            "for c in sys.argv[1:]:\n"
            "    full, src, plan = P.get_next_comment([], c)\n"
            "    print('\\n========== sample for a post: ' + c[:90].replace('\\n', ' ') + '\\n' + full)\n")
    env = {**os.environ, "COLLEGE_BROWSER": "brave", "COLLEGE_RUN_SETTINGS": "run_settings_event.json"}
    r = subprocess.run([PY, "-c", code, *captions], cwd=SRC, env=env, capture_output=True, text=True)
    print("\n".join(l for l in r.stdout.splitlines() if " - INFO - " not in l and "HTTP Request" not in l))


def posted(camp: Path) -> list[tuple[str, str]]:
    try:
        return sqlite3.connect(camp / "data" / "college_comments.db").execute(
            "select handle, college_name from college_comments order by commented_at").fetchall()
    except Exception:
        return []


def skipped(camp: Path) -> int:
    try:
        return sqlite3.connect(camp / "data" / "college_comments.db").execute("select count(*) from college_skips").fetchone()[0]
    except Exception:
        return 0


def run(ev: dict, camp: Path) -> str:
    target = int(ev.get("comments", 30))
    stop = None
    if ev.get("stop_at"):
        hh, mm = map(int, ev["stop_at"].split(":"))
        stop = dt.datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
    why = "all colleges done"
    for attempt in range(1, 6):
        left = target - len(posted(camp))
        if left <= 0:
            why = "target reached"; break
        if stop and dt.datetime.now() >= stop:
            why = f"stop time {ev['stop_at']} reached"; break
        cj = camp / "campaign.json"
        c = json.loads(cj.read_text(encoding="utf-8")); c["comments_per_run"] = left
        cj.write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"run {attempt}: {len(posted(camp))} posted, {left} to go" + (f", stops at {ev['stop_at']}" if stop else ""))
        before = len(posted(camp))
        p = subprocess.Popen(["caffeinate", "-dims", PY, "-u", "-X", "utf8", "college_suite_event.py"], cwd=SRC)
        while p.poll() is None:
            if stop and dt.datetime.now() >= stop:
                log(f"stop time {ev['stop_at']} reached - stopping")
                p.terminate()
                try:
                    p.wait(30)
                except Exception:
                    p.kill()
                why = f"stop time {ev['stop_at']} reached"
                break
            time.sleep(20)
        subprocess.run(["pkill", "-f", "--", f"-profile {FIREFOX_PROFILE}"])
        if why.startswith("stop time"):
            break
        if len(posted(camp)) == before and attempt > 1:
            why = "no more colleges to comment on"; break
        time.sleep(60)
    return why


def telegram(ev: dict, camp: Path, why: str) -> None:
    sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
    try:
        from ntfy_gate import _telegram
        rows = posted(camp)
        lines = "\n".join(f"{i}. {n or h} (@{h})" for i, (h, n) in enumerate(rows, 1))
        msg = (f"Finished at {time.strftime('%H:%M')} ({why}): {len(rows)} comments posted, {skipped(camp)} colleges "
               f"skipped (private / no posts / not found).\n\n{lines}\n\nScheduled jobs that fell in this period were "
               f"not run; all schedules continue normally.")
        log("telegram sent:", _telegram(f"Instagram event campaign done: {ev['name'][:60]}", msg))
    except Exception as e:
        log("telegram failed:", e)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__); return 2
    path = Path(args[0])
    path = path if path.is_absolute() else (PROJ / path if (PROJ / path).exists() else Path.cwd() / path)
    ev = json.loads(path.read_text(encoding="utf-8"))
    log(f"event: {ev['name']}  ({path.name})")
    camp = prepare(ev)
    preview(camp)
    if "--preview-only" in sys.argv:
        return 0
    if "--yes" not in sys.argv:
        ans = input("\nPost comments like these on the city's colleges now? Type yes to start: ").strip().lower()
        if ans not in ("y", "yes"):
            log("not started"); return 0
    why = run(ev, camp)
    log(f"finished: {why}; {len(posted(camp))} comments posted")
    telegram(ev, camp, why)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
