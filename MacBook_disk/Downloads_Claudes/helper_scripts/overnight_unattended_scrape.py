#!/usr/bin/env python3
"""Unattended overnight scrape/enrich — drains all pending work except skip list.

Skips by default (marked done by operator):
  - UK Gov sponsors
  - US H-1B sponsors
  - India college faculty

Runs everything else with pending > 0, no interactive prompts.
Loops until queues empty or --max-hours reached.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

ROOT = Path("/Users/sandeepjain/Downloads/Claudes")
PYTHON = ROOT / ".venv" / "bin" / "python"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

LOG_DIR = ROOT / "logs" / "overnight"
GOV_PENDING_WHERE = """
(
    website IS NULL OR TRIM(COALESCE(website, '')) = ''
    OR email IS NULL OR TRIM(COALESCE(email, '')) = ''
)
AND COALESCE(website, '') NOT IN ('NOT_FOUND', 'NONE_FOUND')
AND UPPER(TRIM(COALESCE(website, ''))) NOT IN (
    'HTTPS://NONE_FOUND', 'HTTP://NONE_FOUND',
    'HTTPS://NONE_FOUND/', 'HTTP://NONE_FOUND/'
)
AND UPPER(TRIM(COALESCE(email, ''))) NOT IN ('NONE_FOUND', 'NOT_FOUND')
"""


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    line = f"[{ts()}] {msg}"
    print(line, flush=True)


def speak(msg: str) -> None:
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen(
            ["say", msg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def count_sql(db: Path, sql: str) -> int:
    if not db.exists():
        return 0
    try:
        conn = sqlite3.connect(str(db), timeout=30.0)
        n = conn.execute(sql).fetchone()[0]
        conn.close()
        return int(n or 0)
    except Exception as e:
        log(f"  WARN count failed {db.name}: {e}")
        return 0


def gov_pending(db: Path, table: str) -> int:
    return count_sql(db, f"SELECT COUNT(*) FROM {table} WHERE {GOV_PENDING_WHERE}")


def flat_email_pending(db: Path, table: str, url_col: str = "website") -> int:
    return count_sql(
        db,
        f"""
        SELECT COUNT(*) FROM {table}
        WHERE {url_col} IS NOT NULL AND TRIM(COALESCE({url_col}, '')) != ''
          AND UPPER(TRIM(COALESCE({url_col}, ''))) NOT IN ('NOT_FOUND','NONE_FOUND')
          AND (email IS NULL OR TRIM(COALESCE(email, '')) = '')
        """,
    )


def company_email_pending(db: Path, companies: str = "companies", emails: str = "emails") -> int:
    return count_sql(
        db,
        f"""
        SELECT COUNT(*) FROM {companies} c
        WHERE c.website IS NOT NULL AND TRIM(COALESCE(c.website, '')) != ''
          AND UPPER(TRIM(COALESCE(c.website, ''))) NOT IN ('NOT_FOUND','NONE_FOUND','NONE')
          AND NOT EXISTS (SELECT 1 FROM {emails} e WHERE e.company_id = c.id)
        """,
    )


@dataclass
class Job:
    name: str
    skip_key: str  # uk / us / india_faculty / ...
    pending_fn: Callable[[], int]
    cwd: Path
    argv: list[str]


def build_jobs() -> list[Job]:
    jobs: list[Job] = []
    jroot = ROOT / "Jobs"

    # Discover Gov enrich wrappers from their CONFIG dicts (authoritative paths/tables)
    import ast
    import re

    skip_label_to_key = {"UK": "uk", "US": "us"}
    for py in sorted(jroot.glob("GovData_*/enrich_*.py")):
        text = py.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"CONFIG\s*=\s*(\{.*?\n\})", text, re.S)
        if not m:
            continue
        try:
            cfg = ast.literal_eval(m.group(1))
        except Exception:
            continue
        label = str(cfg.get("label") or py.parent.name)
        key = skip_label_to_key.get(label, f"gov_{label.lower().replace(' ', '_')}")
        db = Path(cfg["db_path"])
        table = cfg["table"]
        jobs.append(
            Job(
                name=f"Gov enrich: {label}",
                skip_key=key,
                pending_fn=lambda d=db, t=table: gov_pending(d, t),
                cwd=py.parent,
                argv=[str(PYTHON), str(py), "--workers", "15", "--limit", "0"],
            )
        )

    # College email enrichers (not India faculty)
    college = [
        ("Pakistan Colleges", "college_pk", ROOT / "CRM/Colleges/Pakistan", "enrich_emails_pk.py",
         ROOT / "CRM/databases/colleges/pakistan/colleges_pakistan.db", "colleges_pakistan", "website"),
        ("Bangladesh Colleges", "college_bd", ROOT / "CRM/Colleges/Bangladesh", "enrich_emails_bd.py",
         ROOT / "CRM/databases/colleges/bangladesh/colleges_bangladesh.db", "colleges_bangladesh", "website"),
        ("Indonesia Colleges", "college_id", ROOT / "CRM/Colleges/Indonesia", "enrich_emails_id.py",
         ROOT / "CRM/databases/colleges/indonesia/colleges_indonesia.db", "colleges_indonesia", "website"),
        ("Sri Lanka Colleges", "college_lk", ROOT / "CRM/Colleges/Sri_Lanka", "enrich_emails_lk.py",
         ROOT / "CRM/databases/colleges/sri_lanka/colleges_srilanka.db", "colleges", "website"),
        ("Nepal Colleges", "college_np", ROOT / "CRM/Colleges/Nepal", "enrich_emails_np.py",
         ROOT / "CRM/databases/colleges/nepal/colleges_nepal.db", "colleges", "website"),
    ]
    for name, key, cwd, script, db, table, url_col in college:
        py = cwd / script
        if not py.exists():
            continue
        jobs.append(
            Job(
                name=name,
                skip_key=key,
                pending_fn=lambda d=db, t=table, u=url_col: flat_email_pending(d, t, u),
                cwd=cwd,
                argv=[str(PYTHON), str(py), "--workers", "15", "--limit", "0"],
            )
        )

    # Company email scrapers via shared scrape_emails.py + config
    company = [
        ("India Companies emails", "co_in", "Configs/config_india.json",
         ROOT / "CRM/databases/companies/india/companies_india.db"),
        ("Pakistan Companies emails", "co_pk", "Configs/config_pakistan.json",
         ROOT / "CRM/databases/companies/pakistan/companies_pakistan.db"),
        ("Bangladesh Companies emails", "co_bd", "Configs/config_bangladesh.json",
         ROOT / "CRM/databases/companies/bangladesh/companies_bangladesh.db"),
        ("Indonesia Companies emails", "co_id", "Configs/config_indonesia.json",
         ROOT / "CRM/databases/companies/indonesia/companies_indonesia.db"),
        ("Naukri India emails", "naukri_in", "Configs/naukri_config.json",
         ROOT / "CRM/Companies/India/companies_india.db"),
        ("NaukriGulf emails", "naukri_gulf", "Configs/naukrigulf_config.json",
         ROOT / "CRM/Companies/Gulf/companies_gulf.db"),
    ]
    scrape_py = ROOT / "CRM" / "python_scripts" / "scrape_emails.py"
    for name, key, cfg_rel, db in company:
        cfg = ROOT / "CRM" / cfg_rel
        if not cfg.exists() or not scrape_py.exists():
            continue
        # Prefer search_db from config when present
        try:
            search_db = json.loads(cfg.read_text(encoding="utf-8")).get("search_db") or str(db)
            db_path = Path(search_db)
        except Exception:
            db_path = db
        jobs.append(
            Job(
                name=name,
                skip_key=key,
                pending_fn=lambda d=db_path: company_email_pending(d),
                cwd=ROOT / "CRM",
                argv=[str(PYTHON), str(scrape_py), "--workers", "15", str(cfg)],
            )
        )

    return jobs


DEFAULT_SKIP = {"uk", "us", "india_faculty"}


def run_job(job: Job, log_fp) -> int:
    pending = job.pending_fn()
    log(f">>> START {job.name} | pending={pending}")
    log_fp.write(f"[{ts()}] START {job.name} pending={pending}\n")
    log_fp.flush()
    if pending <= 0:
        log(f"<<< SKIP {job.name} (nothing pending)")
        return 0
    speak(f"{job.name} starting, {pending} pending")
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    try:
        proc = subprocess.run(
            job.argv,
            cwd=str(job.cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        code = proc.returncode
    except Exception as e:
        log(f"<<< FAIL {job.name}: {e}")
        log_fp.write(f"[{ts()}] FAIL {job.name}: {e}\n")
        log_fp.flush()
        return 1
    left = job.pending_fn()
    log(f"<<< DONE {job.name} exit={code} remaining={left}")
    log_fp.write(f"[{ts()}] DONE {job.name} exit={code} remaining={left}\n")
    log_fp.flush()
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description="Unattended overnight scrape/enrich")
    parser.add_argument("--max-hours", type=float, default=24.0, help="Stop after N hours (default 24)")
    parser.add_argument(
        "--include-done",
        action="store_true",
        help="Also run UK / US (normally skipped as done)",
    )
    parser.add_argument(
        "--only",
        type=str,
        default="",
        help="Comma-separated skip_keys to run only those jobs",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print plan and exit")
    args = parser.parse_args()

    skip = set(DEFAULT_SKIP)
    if args.include_done:
        skip -= {"uk", "us"}

    only = {x.strip() for x in args.only.split(",") if x.strip()}

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOG_DIR / f"overnight_{stamp}.log"

    jobs = build_jobs()
    # Warn if skipped "done" still has pending
    for j in jobs:
        if j.skip_key in DEFAULT_SKIP:
            p = j.pending_fn()
            if p > 0:
                log(f"NOTE: {j.name} marked done/skipped but DB still shows pending={p}")

    plan = []
    for j in jobs:
        if only and j.skip_key not in only:
            continue
        if j.skip_key in skip and not only:
            continue
        p = j.pending_fn()
        plan.append((j, p))

    log("=" * 72)
    log("OVERNIGHT UNATTENDED SCRAPE")
    log(f"Log file: {log_path}")
    log(f"Max hours: {args.max_hours}")
    log(f"Skipping: {', '.join(sorted(skip)) or '(none)'}")
    log("=" * 72)
    for j, p in plan:
        log(f"  [{'RUN' if p > 0 else 'idle'}] {j.name}: pending={p}")
    if args.dry_run:
        return 0

    speak("Overnight scraper starting. No input required.")
    deadline = time.monotonic() + max(0.1, args.max_hours) * 3600.0
    cycle = 0
    fail_streak: dict[str, int] = {}
    disabled: set[str] = set()
    with open(log_path, "a", encoding="utf-8") as log_fp:
        log_fp.write(f"[{ts()}] overnight start max_hours={args.max_hours} skip={sorted(skip)}\n")
        while time.monotonic() < deadline:
            cycle += 1
            log(f"--- Cycle {cycle} ---")
            ran_any = False
            for j, _ in plan:
                if time.monotonic() >= deadline:
                    log("Max hours reached — stopping.")
                    break
                if j.skip_key in skip and not only:
                    continue
                if only and j.skip_key not in only:
                    continue
                if j.skip_key in disabled:
                    continue
                before = j.pending_fn()
                if before <= 0:
                    continue
                ran_any = True
                code = run_job(j, log_fp)
                after = j.pending_fn()
                # Treat non-zero exit OR no progress as a streak failure
                if code != 0 or after >= before:
                    fail_streak[j.skip_key] = fail_streak.get(j.skip_key, 0) + 1
                    if fail_streak[j.skip_key] >= 2:
                        disabled.add(j.skip_key)
                        log(
                            f"!!! Disabling {j.name} after {fail_streak[j.skip_key]} "
                            f"failed/no-progress attempts (was pending={before})"
                        )
                        log_fp.write(
                            f"[{ts()}] DISABLE {j.name} streak={fail_streak[j.skip_key]}\n"
                        )
                        log_fp.flush()
                else:
                    fail_streak[j.skip_key] = 0
            if not ran_any:
                log("All selected queues empty — overnight complete.")
                speak("Overnight scraper finished. All selected queues are empty.")
                log_fp.write(f"[{ts()}] all queues empty\n")
                break
            # Brief pause between cycles
            time.sleep(5)
        else:
            log("Max hours reached with work possibly remaining.")
            speak("Overnight scraper stopped after time limit.")

    # Final summary
    log("=" * 72)
    log("FINAL PENDING")
    for j, _ in plan:
        log(f"  {j.name}: {j.pending_fn()}")
    log(f"Detailed log: {log_path}")
    log("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
