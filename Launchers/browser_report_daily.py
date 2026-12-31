#!/usr/bin/env python3
"""Daily browser performance report (user 2026-12-29) -> Telegram.

For the last 24 h (or --hours N): per browser (Firefox, Edge, Brave, Chrome) the scheduled runs, how many ended OK,
and how often Selenium lost its link to the browser ("drops": invalid session id, window closed, Marionette errors).
Reads only the job logs; opens no browser and no website.

Which job uses which browser (Mac, 29 Dec 2026):
  Firefox: Instagram @jain35 step, X @bangles65 (likes, MP replies, InternSafar tweets), LinkedIn Easy Apply waves,
           LinkedIn likes, Instagram designer / @suneelcoach / weekly comments
  Edge:    WhatsApp messages, X @AppKiAawaz, Campus Script (on demand)
  Brave:   Instagram @internsafar2026 step
  Chrome:  no scheduled job on the Mac (the ATS jobs that used it moved to the Windows laptop on 25 Dec)

    python3 browser_report_daily.py [--hours 24] [--dry-run]     (--dry-run: print only, no Telegram)
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import os
import re
import sys

LOGS = "/Volumes/Seagate/Launchers/logs"
EASY = os.path.expanduser("~/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs")
DROP_RE = re.compile(
    r"invalid session id|session deleted|browser has closed the connection|target window already closed|"
    r"not connected to DevTools|chrome not reachable|lost the Edge connection|connection to Edge lost|"
    r"Failed to decode response from marionette|Could not attach Selenium to Firefox|connect on port 28\d\d failed|"
    r"Browsing context has been discarded|NoSuchWindowException|Target page, context or browser has been closed", re.I)
# 2026-12-29 (user): also the INTERMITTENT problems (the run may still end OK): each category counted per browser,
# with the job and the times.
GLITCHES = [
    ("connection drop / re-attach", re.compile(r"invalid session id|session deleted|browser has closed the connection|"
        r"target window already closed|not connected to DevTools|chrome not reachable|lost the Edge connection|"
        r"connection to Edge lost|re-attaching|attaching again|Failed to decode response from marionette|"
        r"Could not attach Selenium to Firefox|connect on port 28\d\d failed|Browsing context has been discarded|"
        r"NoSuchWindowException|Target page, context or browser has been closed|Edge crashed", re.I)),
    ("action not confirmed", re.compile(r"not confirmed|Like not confirmed|follow [^:]*: (FAIL|UNSURE)", re.I)),
    ("typing problem", re.compile(r"could not be cleared|typing over it|typed text incomplete|Could not type|"
        r"does not match the message", re.I)),
    ("timeout / hang", re.compile(r"Read timed out|timed out|TimeoutException|no sent mark", re.I)),
]
TIME_RE = re.compile(r"(?:^|\s)(\d{2}:\d{2})(?::\d{2})?")
HEADER_RE = re.compile(r"^=+ (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (.*)")
END_RE = re.compile(r"(finished|DONE)[^\n]*?exit(?: code)? (-?\d+)", re.I)

# log file -> (browser, job name)
JOBS = {
    "scheduled_bangles_likes.log": ("Firefox", "X @bangles65 likes"),
    "scheduled_mp_replies.log": ("Firefox", "X @bangles65 MP replies"),
    "scheduled_twitter.log": ("Firefox", "X @bangles65 InternSafar tweets"),
    "scheduled_linkedin_likes.log": ("Firefox", "LinkedIn likes"),
    "scheduled_designer_comment.log": ("Firefox", "Instagram @soul__n__souk comment"),
    "scheduled_suneelcoach_comment.log": ("Firefox", "Instagram @suneelcoach comment"),
    "scheduled_weekly_instagram_comments.log": ("Firefox", "Instagram weekly comments"),
    "scheduled_whatsapp_posters.log": ("Edge", "WhatsApp messages"),
    "scheduled_x_engage.log": ("Firefox", "X @AppKiAawaz"),   # 2026-12-30: moved from Edge
    "scheduled_campus_hiring.log": ("Edge", "Campus Script"),
}
BROWSERS = ["Firefox", "Edge", "Brave", "Chrome"]


def new_stats():
    return {"runs": 0, "ok": 0, "problem": 0, "drops": 0, "drop_jobs": {}, "problems": [],
            "glitch": {}}      # category -> {job: [times]}


def glitches(stats, browser, job, lines, default_time):
    """Count every intermittent problem line of one run (or one Instagram step)."""
    for ln in lines:
        if "puffpatch" in ln or "HTTP Request" in ln:
            continue
        for cat, rx in GLITCHES:
            if rx.search(ln):
                m = TIME_RE.search(ln)
                stats[browser]["glitch"].setdefault(cat, {}).setdefault(job, []).append(m.group(1) if m else default_time)
                break


def add(stats, browser, job, ok, drops, note=""):
    s = stats[browser]
    s["runs"] += 1
    s["ok" if ok else "problem"] += 1
    if drops:
        s["drops"] += drops
        s["drop_jobs"][job] = s["drop_jobs"].get(job, 0) + drops
    if not ok:
        s["problems"].append(f"{job}{': ' + note if note else ''}")


def runs_in(path, since):
    """Split a wrapper log into runs (header line ... next header). Yields (start, title, lines)."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    cur = None
    for line in text:
        m = HEADER_RE.match(line)
        if m:
            if cur:
                yield cur
            try:
                t = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                cur = None
                continue
            cur = (t, m.group(2), []) if t >= since else None
            continue
        if cur:
            cur[2].append(line)
    if cur:
        yield cur


def wrapper_jobs(stats, since):
    for fn, (browser, job) in JOBS.items():
        for t, title, lines in runs_in(os.path.join(LOGS, fn), since):
            body = "\n".join(lines)
            if re.search(r"not run|SKIPPED|alternate days only", title + "\n" + body[:400], re.I) and not END_RE.search(body):
                continue                                   # the job did not run (its day / slot rule)
            drops = sum(1 for ln in lines if DROP_RE.search(ln))
            glitches(stats, browser, job, lines, f"{t:%H:%M}")
            m = None
            for m in END_RE.finditer(body):
                pass
            if m is None:
                ok, note = False, "no end line (stopped or still running)"
            else:
                ok = m.group(2) == "0"
                note = "" if ok else f"exit {m.group(2)}"
            zero = re.search(r"DONE: 0 (like\(s\)|post\(s\) liked|sent)", body)     # ran, but achieved nothing
            if ok and zero:
                ok, note = False, "0 done (" + zero.group(1).replace("(s)", "s") + ")"
            if re.search(r"HARD STOP|hard stop: .* stopped", body):
                ok, note = False, (note + ", " if note else "") + "hard stop reached"
            add(stats, browser, job, ok, drops, f"{t:%H:%M} {note}")


def instagram(stats, since):
    """One Instagram run = @jain35 step (Firefox) + @internsafar2026 step (Brave)."""
    for t, title, lines in runs_in(os.path.join(LOGS, "scheduled_instagram.log"), since):
        step, drops = None, {"Firefox": 0, "Brave": 0}
        step_lines = {"Firefox": [], "Brave": []}
        for ln in lines:
            if step:
                step_lines[step].append(ln)
            if "START comments jain35" in ln or "START suneel" in ln.lower():
                step = "Firefox"
            elif "START comments internsafar" in ln:
                step = "Brave"
            elif step and DROP_RE.search(ln):
                drops[step] += 1
        body = "\n".join(lines)
        for browser, who in (("Firefox", "@jain35"), ("Brave", "@internsafar2026")):
            glitches(stats, browser, f"Instagram {who}", step_lines[browser], f"{t:%H:%M}")
            m = re.search(re.escape(who) + r": (\d+) comments - ([A-Z]+)[^\n]*", body)
            if not m:
                continue
            status = m.group(2)
            ok = status in ("OK", "STOPPED") and "error" not in m.group(0).lower()   # STOPPED = planned time end
            note = f"{t:%H:%M} {m.group(1)} comments, {m.group(0).split(' - ', 1)[1][:40]}"
            if status == "SKIPPED":
                continue
            add(stats, browser, f"Instagram {who}", ok and int(m.group(1)) > 0, drops[browser], note)


def easy_apply(stats, since):
    for f in sorted(glob.glob(os.path.join(EASY, "single_wave*_*.log"))):
        m = re.search(r"single_wave(\d)_(\d{8}_\d{6})\.log$", f)
        if not m:
            continue
        t = dt.datetime.strptime(m.group(2), "%Y%m%d_%H%M%S")
        if t < since:
            continue
        txt = open(f, encoding="utf-8", errors="replace").read()
        drops = len(DROP_RE.findall(txt))
        glitches(stats, "Firefox", "LinkedIn Easy Apply", txt.splitlines(), f"{t:%H:%M}")
        d = re.search(r"SINGLE_WAVE_DONE wave=\d code=(-?\d+)", txt)
        ok = bool(d and d.group(1) == "0")
        add(stats, "Firefox", "LinkedIn Easy Apply", ok, drops, f"{t:%H:%M} wave {m.group(1)}" + ("" if d else " no end line"))


def build(hours: float) -> tuple[str, str]:
    now = dt.datetime.now()
    since = now - dt.timedelta(hours=hours)
    stats = {b: new_stats() for b in BROWSERS}
    wrapper_jobs(stats, since)
    instagram(stats, since)
    easy_apply(stats, since)
    lines = [f"Last {hours:g} h ({since:%d %b %H:%M} - {now:%d %b %H:%M})", ""]
    ranked = []
    for b in BROWSERS:
        s = stats[b]
        if not s["runs"]:
            lines.append(f"{b}: not used" + (" on the Mac (ATS moved to Windows)" if b == "Chrome" else ""))
            continue
        n_all = sum(len(v) for c in s["glitch"].values() for v in c.values())
        rate = (s["drops"] + n_all) / s["runs"]           # 2026-12-29: intermittent problems count too
        ranked.append((rate, -s["ok"] / s["runs"], b))
        lines.append(f"{b}: {s['runs']} runs, {s['ok']} OK, {s['problem']} with a problem, "
                     f"{s['drops']} connection drop(s)")
        if s["drop_jobs"]:
            lines.append("  drops: " + ", ".join(f"{j} {n}" for j, n in sorted(s["drop_jobs"].items(), key=lambda x: -x[1])))
        n_gl = sum(len(v) for c in s["glitch"].values() for v in c.values())
        lines.append(f"  intermittent problems (run may still end OK): {n_gl}")
        for cat, _rx in GLITCHES:
            jobs = s["glitch"].get(cat)
            if not jobs:
                continue
            lines.append(f"  - {cat}: {sum(len(v) for v in jobs.values())}")
            for j, times in sorted(jobs.items(), key=lambda x: -len(x[1])):
                shown = ", ".join(times[:8]) + (f" (+{len(times) - 8})" if len(times) > 8 else "")
                lines.append(f"      {j}: {len(times)} at {shown}")
        for p in s["problems"][:5]:
            lines.append("  problem: " + p)
        if len(s["problems"]) > 5:
            lines.append(f"  ... and {len(s['problems']) - 5} more")
    if ranked:
        ranked.sort()
        best = [b for r, o, b in ranked if (r, o) == ranked[0][:2]]
        lines += ["", "Most reliable today: " + " and ".join(best) + " (fewest drops and intermittent problems per run)."]
    title = "Browser report"
    if any(stats[b]["drops"] for b in BROWSERS):
        title += " - drops: " + ", ".join(f"{b} {stats[b]['drops']}" for b in BROWSERS if stats[b]["drops"])
    else:
        title += " - no connection drops"
    return title, "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    title, body = build(a.hours)
    print(title); print(body)
    out = os.path.join(LOGS, "browser_reports")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"browser_report_{dt.datetime.now():%Y%m%d_%H%M}.txt"), "w", encoding="utf-8") as f:
        f.write(title + "\n" + body + "\n")
    if a.dry_run:
        return 0
    sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
    from ntfy_gate import _telegram
    return 0 if _telegram(title, body) else 1


if __name__ == "__main__":
    sys.exit(main())
