"""Script 00: one-shot pipeline after you have saved Google result pages (SingleFile export).

  1. Import every Workday-Search*.html in the project root (Script 2) and list each new site's open jobs (--expand)
  2. Apply to eligible pending jobs (Script 3): new sites first, 1 job per site, max N per run
  3. Write a run summary (applied / needs review with reasons / failures) to data\\reports\\

  python 00_Run_Full_Pipeline\\run_full_pipeline.py [--dry-run] [--max 5] [--per-site 1] [--browser chrome|firefox]

Every needs_review / failed line is something to teach the script next (new question, new widget, new layout).
"""
import argparse
import html
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # ATS\Workday (step folders 01-03)
sys.path.insert(0, str(ROOT.parent))                   # ATS root (shared/, config/, data/)
from shared import common as C  # noqa: E402

PY = sys.executable
REPORTS = C.DATA / "reports"
REPORTS.mkdir(exist_ok=True)


def run(args: list[str]) -> int:
    print("\n$", " ".join(Path(a).name if a.endswith(".py") else a for a in args), flush=True)
    return subprocess.call([PY, "-u", *args], cwd=ROOT)


def _skip_reason(note: str) -> str:
    n = (note or "").lower()
    for key, label in (("online assessment", "online assessment required (do it by hand)"),
                       ("site frozen", "employer site frozen (unusable, also by hand)"),
                       ("employer parked", "employer parked"),
                       ("posting requirement", "posting legally excludes (citizenship/clearance)"),
                       ("no apply button", "posting closed"), ("already applied", "already applied"),
                       ("captcha", "captcha (policy)"), ("social sign-in", "social sign-in only (policy)")):
        if key in n:
            return label
    return "other skip"


def success_lines(con) -> list[str]:
    """Technical success rate: applied / (applied + technical failures). Skips for non-technical reasons
    (closed posting, legal exclusion, captcha, social-only sign-in) are NOT failures."""
    rows = con.execute("SELECT status, notes FROM workday_jobs WHERE status != 'pending'").fetchall()
    applied = sum(r["status"] == "applied" for r in rows)
    tech = [r for r in rows if r["status"] in ("failed", "needs_review")]
    skips = {}
    for r in rows:
        if r["status"] == "skipped":
            k = _skip_reason(r["notes"])
            skips[k] = skips.get(k, 0) + 1
    denom = applied + len(tech)
    rate = f"{100 * applied / denom:.0f}%" if denom else "n/a"
    # first-attempt rate from live result logs (how often a job worked without a fix in between)
    first = {}
    for f in sorted((C.DATA / "results").glob("result_*.json")):
        try:
            r = json.loads(f.read_text(encoding="utf8"))
        except Exception:
            continue
        if r.get("live") and r["result"] not in ("skipped",):
            first.setdefault(r["job_url"], r["result"])
    ft = sum(v == "applied" for v in first.values())
    out = [f"TECHNICAL SUCCESS (since project start): {applied} applied / {denom} attempted = {rate}   "
           f"(technical failures: {len(tech)})",
           f"First-attempt success: {ft}/{len(first)}" + (f" = {100 * ft / len(first):.0f}%" if first else ""),
           "Not counted as failures: " + (", ".join(f"{k}={v}" for k, v in skips.items()) or "none")]
    for r in tech:
        out.append(f"  technical failure: {(r['notes'] or '')[:140]}")
    return out


def summary(started_ts: float, started_iso: str, live: bool) -> Path:
    results = []
    for f in sorted((C.DATA / "results").glob("result_*.json")):
        try:
            if int(f.stem.split("_")[1]) >= int(started_ts):
                results.append(json.loads(f.read_text(encoding="utf8")))
        except Exception:
            pass
    con = C.db()
    totals = dict(con.execute("SELECT status, COUNT(*) FROM workday_jobs GROUP BY status").fetchall())
    sites = con.execute("SELECT host, site, apply_mode FROM workday_sites ORDER BY host").fetchall()
    by = {}
    for r in results:
        by.setdefault(r["result"], []).append(r)

    lines = [f"Run started {started_iso} ({'LIVE' if live else 'DRY-RUN'})", ""]
    for k in ("applied", "needs_review", "failed", "skipped", "dry_run_reached_review", "dry_run_account_required"):
        for r in by.get(k, []):
            lines.append(f"[{k}] {r.get('title')} | {r['job_url']}")
            if r.get("why"):
                lines.append(f"      why: {r['why']}")
            for f in r.get("fallbacks", []):
                lines.append(f"      GUESSED (add a real rule to answers.json): {f}")
            lines.append(f"      screenshots: {r.get('screenshots')}")
    n_run = {k: len(v) for k, v in by.items()}
    tech_run = n_run.get("needs_review", 0) + n_run.get("failed", 0) + n_run.get("stuck", 0)
    lines += ["", f"THIS RUN: {n_run.get('applied', 0)} applied, {tech_run} technical failures, {n_run.get('skipped', 0)} skipped"] + success_lines(con)
    stuck = C._read_stuck()["employers"]
    if stuck:
        lines += ["", "Stuck employers (data\\stuck_employers.json):"]
        for key, e in sorted(stuck.items(), key=lambda kv: -kv[1]["count"]):
            lines.append(f"  {'PARKED ' if e['parked'] else ''}{e['tenant']}/{e['site']}: {e['count']}x, "
                         f"last at step '{e.get('last_step')}': {e.get('last_reason', '')[:150]}")
    lines += ["", "DB totals: " + ", ".join(f"{k}={v}" for k, v in sorted(totals.items())),
              "Sites: " + ", ".join(f"{s['host'].split('.')[0]}/{s['site']}={s['apply_mode']}" for s in sites)]
    text = "\n".join(lines)
    print("\n" + "=" * 70 + "\n" + text + "\n" + "=" * 70)

    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    out = REPORTS / f"pipeline_{stamp}.html"
    out.write_text(f"<!doctype html><meta charset=utf-8><title>ATS pipeline {stamp}</title>"
                   f"<pre style='font:14px Consolas,monospace;white-space:pre-wrap'>{html.escape(text)}</pre>",
                   encoding="utf8")
    (REPORTS / "pipeline_latest.html").write_text(out.read_text(encoding="utf8"), encoding="utf8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="walk forms but never register or submit")
    ap.add_argument("--max", type=int, default=C.load_json("settings.json")["max_per_run"])
    ap.add_argument("--per-site", type=int, default=C.load_json("settings.json").get("per_site_per_run", 1))
    ap.add_argument("--browser", default=C.load_json("settings.json")["browser"], choices=["chrome", "firefox"])
    ap.add_argument("--skip-import", action="store_true", help="only apply to what is already in the DB")
    ap.add_argument("--retry", action="store_true", help="also retry failed / needs_review jobs (after a fix)")
    a = ap.parse_args()

    started_ts, started_iso = time.time(), C.now()
    files = C.saved_pages()
    print(f"Saved result pages found: {len(files)}")
    for f in files:
        print("  ", f.name)
    mode = "DRY-RUN" if a.dry_run else "LIVE"
    pending = C.db().execute("SELECT COUNT(*) FROM workday_jobs WHERE status='pending'").fetchone()[0]
    C.notify(f"Workday job applications started ({mode})",
             f"{time.strftime('%d %b %H:%M')}\nNew Google pages: {len(files)}\nJobs pending before import: {pending}\n"
             f"This run: up to {a.max} jobs, max {a.per_site} per company.", tags="rocket")
    try:
        _run_pipeline(a, started_ts, started_iso)
    except Exception as e:
        C.notify(f"Workday job applications CRASHED ({mode})", f"{type(e).__name__}: {e}"[:500], tags="rotating_light", priority="high")
        raise


def _counts_since(started_ts: float) -> dict:
    out = {}
    for f in (C.DATA / "results").glob("result_*.json"):
        try:
            if int(f.stem.split("_")[1]) >= int(started_ts):
                r = json.loads(f.read_text(encoding="utf8"))["result"]
                out[r] = out.get(r, 0) + 1
        except Exception:
            pass
    return out


def _run_pipeline(a, started_ts: float, started_iso: str):
    if not a.skip_import:
        rc = run([str(ROOT / "02_Import_Workday_Sites_From_Google_HTML" / "import_workday_sites.py"), "--expand"])
        if rc:
            print(f"Import step failed (exit {rc}); continuing with jobs already in the DB.")

    apply_args = [str(ROOT / "03_Apply_Workday_Jobs" / "apply_workday_jobs.py"),
                  "--max", str(a.max), "--per-site", str(a.per_site), "--browser", a.browser]
    if not a.dry_run:
        apply_args.append("--live")
    if a.retry:
        apply_args.append("--retry")
    run(apply_args)

    out = summary(started_ts, started_iso, not a.dry_run)
    print("Report:", out)

    # ---- result notification
    con = C.db()
    n = _counts_since(started_ts)
    mins = int((time.time() - started_ts) / 60)
    tech = n.get("needs_review", 0) + n.get("failed", 0) + n.get("stuck", 0)
    parked = [k.split(".")[0] for k, e in C._read_stuck()["employers"].items() if e["parked"]]
    pending = con.execute("SELECT COUNT(*) FROM workday_jobs WHERE status='pending'").fetchone()[0]
    labels = {"applied": "Applied", "needs_review": "Needs review", "failed": "Failed", "stuck": "Stuck",
              "skipped": "Skipped", "dry_run_reached_review": "Dry run reached review (not submitted)",
              "dry_run_account_required": "Dry run stopped: account needed (dry runs never create accounts)"}
    shown = [f"{labels.get(k, k)}: {v}" for k, v in sorted(n.items(), key=lambda kv: -kv[1])]
    body = ((f"DRY RUN - nothing was submitted. Jobs processed: {sum(n.values())}\n" if a.dry_run
             else f"Jobs processed: {sum(n.values())}\n")
            + "\n".join(shown) + ("\n" if shown else "No jobs processed\n")
            + f"Duration: {mins} min   Still pending: {pending}\n"
            + success_lines(con)[0].replace("TECHNICAL SUCCESS (since project start): ", "All-time success: ") + "\n"
            + (f"Parked employers: {', '.join(parked)}\n" if parked else "")
            + "Report: data\\reports\\pipeline_latest.html")
    title = (f"Workday job applications, TEST RUN finished: {sum(n.values())} jobs checked, nothing submitted" if a.dry_run
             else f"Workday job applications finished: {n.get('applied', 0)} applied, {tech} need a fix")
    # 2026-12-18 user: the Telegram says ONLY how many were submitted and how many failed (details: failure report)
    if not a.dry_run:
        title, body = f"Workday: {n.get('applied', 0)} submitted, {tech} failed", ""
    C.notify(title,
             body, tags="white_check_mark" if not tech else "warning", priority="default" if not tech else "high")


if __name__ == "__main__":
    main()

