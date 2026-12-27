#!/usr/bin/env python3
"""
Sequential GCC verify+send for Europe countries (one country after another).

Default chain (Slovakia / Ireland excluded — send Ireland separately later):
  Czechia, Switzerland, Romania, Netherlands, Italy, Hungary, Portugal,
  Spain, Germany, France, Finland, Denmark, Belgium

Each country uses elasticmail/<Country>/send_emails.py + mail_config.json
and its own tracking DB. Safe to run while europe_company_scrape continues
on later countries (this script can wait until a country's scrape is ready).

    python3 run_remaining_gcc_sends.py
    python3 run_remaining_gcc_sends.py --dry-run
    python3 run_remaining_gcc_sends.py --no-wait
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ELASTICMAIL_ROOT = Path(__file__).resolve().parent
SCRAPE_ROOT = ELASTICMAIL_ROOT / "europe_company_scrape"
CLAUDES_ROOT = ELASTICMAIL_ROOT.parent

# User already sent / will send Ireland separately after scrape finishes.
DEFAULT_SKIP = (
    "Slovakia",
    "Ireland",
    "Poland",
    "Austria",
    "United_Kingdom",
)

DEFAULT_CHAIN = (
    "Czechia",
    "Switzerland",
    "Romania",
    "Netherlands",
    "Italy",
    "Hungary",
    "Portugal",
    "Spain",
    "Germany",
    "France",
    "Finland",
    "Denmark",
    "Belgium",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def local_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def resolve_python() -> str:
    venv = CLAUDES_ROOT / ".venv" / "bin" / "python"
    if venv.is_file() and os.access(venv, os.X_OK):
        return str(venv)
    return sys.executable or "python3"


def scrape_status(country: str) -> dict:
    """
    ready=True  → safe to send
    terminal=True → stop waiting (skip country); e.g. scrape finished with 0 emails
    """
    country_dir = SCRAPE_ROOT / country
    dbs = list((country_dir / "data").glob("companies_*.db"))
    if not dbs:
        return {
            "ready": False,
            "terminal": False,
            "reason": "no scrape DB",
            "companies": 0,
            "emails": 0,
            "queries": {},
            "db": None,
        }
    db = dbs[0]
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        companies = con.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        emails = con.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
        q = dict(
            con.execute(
                "SELECT status, COUNT(*) FROM search_queries GROUP BY status"
            ).fetchall()
        )
        con.close()
    except Exception as exc:
        return {
            "ready": False,
            "terminal": False,
            "reason": f"DB error: {exc}",
            "companies": 0,
            "emails": 0,
            "queries": {},
            "db": str(db),
        }

    pending = int(q.get("pending", 0) or 0)
    running = int(q.get("running", 0) or 0)
    done = int(q.get("done", 0) or 0)
    failed = int(q.get("failed", 0) or 0)
    total = pending + running + done + failed

    if total == 0:
        ready, terminal, reason = False, False, "no queries seeded yet"
    elif pending > 0 or running > 0:
        ready, terminal, reason = (
            False,
            False,
            f"scrape still active (pending={pending} running={running})",
        )
    elif emails <= 0:
        # Scrape finished but nothing to mail — must NOT wait forever.
        ready, terminal, reason = False, True, "scrape complete but emails=0"
    else:
        ready, terminal, reason = True, False, "scrape complete"

    return {
        "ready": ready,
        "terminal": terminal,
        "reason": reason,
        "companies": companies,
        "emails": emails,
        "queries": q,
        "db": str(db),
    }


def wait_until_ready(
    country: str,
    log_fh,
    *,
    poll_seconds: int,
    max_wait_hours: float | None,
) -> dict:
    """Poll until scrape is ready, terminal (skip), or max_wait_hours."""
    t0 = time.time()
    while True:
        st = scrape_status(country)
        if st["ready"] or st.get("terminal"):
            return st
        elapsed_h = (time.time() - t0) / 3600.0
        msg = (
            f"[{local_now()}] WAIT {country}: {st['reason']} | "
            f"cos={st['companies']} emails={st['emails']} queries={st['queries']} "
            f"(waited {elapsed_h:.2f}h)"
        )
        print(msg, flush=True)
        log_fh.write(msg + "\n")
        log_fh.flush()
        if max_wait_hours is not None and elapsed_h >= max_wait_hours:
            st["timed_out"] = True
            return st
        time.sleep(max(15, poll_seconds))


def run_one_country(
    country: str,
    python_bin: str,
    log_fh,
    *,
    wait: bool,
    poll_seconds: int,
    max_wait_hours: float | None,
    extra_args: list[str],
) -> int:
    send_dir = ELASTICMAIL_ROOT / country
    send_py = send_dir / "send_emails.py"
    cfg = send_dir / "mail_config.json"
    if not send_py.is_file():
        msg = f"[{local_now()}] SKIP {country}: missing send_emails.py"
        print(msg, flush=True)
        log_fh.write(msg + "\n")
        log_fh.flush()
        return 2
    if not cfg.is_file():
        msg = f"[{local_now()}] SKIP {country}: missing mail_config.json"
        print(msg, flush=True)
        log_fh.write(msg + "\n")
        log_fh.flush()
        return 2

    if wait:
        st = wait_until_ready(
            country,
            log_fh,
            poll_seconds=poll_seconds,
            max_wait_hours=max_wait_hours,
        )
        if not st.get("ready"):
            msg = (
                f"[{local_now()}] SKIP {country}: not ready after wait "
                f"({st.get('reason')})"
            )
            print(msg, flush=True)
            log_fh.write(msg + "\n")
            log_fh.flush()
            return 3
    else:
        st = scrape_status(country)
        if not st.get("ready"):
            msg = (
                f"[{local_now()}] SKIP {country}: {st.get('reason')} "
                f"(use default wait mode, or scrape first)"
            )
            print(msg, flush=True)
            log_fh.write(msg + "\n")
            log_fh.flush()
            return 3

    header = (
        f"\n{'=' * 72}\n"
        f"[{local_now()}] START SEND {country}\n"
        f"  dir={send_dir}\n"
        f"  scrape: companies={st.get('companies')} emails={st.get('emails')} "
        f"queries={st.get('queries')}\n"
        f"  db={st.get('db')}\n"
        f"{'=' * 72}"
    )
    print(header, flush=True)
    log_fh.write(header + "\n")
    log_fh.flush()

    cmd = [python_bin, str(send_py), "--no-prompt", *extra_args]
    t0 = time.time()
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(send_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log_fh.write(line)
            log_fh.flush()
        code = int(proc.wait() or 0)
    except Exception:
        code = 1
        tb = traceback.format_exc()
        print(tb, flush=True)
        log_fh.write(tb + "\n")
        log_fh.flush()

    elapsed = time.time() - t0
    footer = (
        f"[{local_now()}] END SEND {country} exit={code} "
        f"elapsed={elapsed / 3600:.2f}h"
    )
    print(footer, flush=True)
    log_fh.write(footer + "\n")
    log_fh.flush()
    return code


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sequential Europe GCC sends (Czechia → Belgium)"
    )
    parser.add_argument(
        "--countries",
        nargs="*",
        default=None,
        help="Override country folder names",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Do not wait for scrape; skip countries that are not ready",
    )
    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=120,
        help="Seconds between scrape-ready checks (default 120)",
    )
    parser.add_argument(
        "--max-wait-hours",
        type=float,
        default=None,
        help="Max hours to wait per country (default: unlimited)",
    )
    parser.add_argument(
        "--stop-on-error",
        action="store_true",
        help="Stop the chain if a country send fails (default: continue)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print country readiness and exit (no sends)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Pass --limit N to every country send (optional cap)",
    )
    args = parser.parse_args()

    countries = list(args.countries) if args.countries else list(DEFAULT_CHAIN)
    skip = {c.casefold() for c in DEFAULT_SKIP}
    countries = [c for c in countries if c.casefold() not in skip]
    countries = [
        c
        for c in countries
        if (ELASTICMAIL_ROOT / c / "send_emails.py").is_file()
    ]

    python_bin = resolve_python()
    logs_dir = ELASTICMAIL_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = logs_dir / f"remaining_gcc_send_{stamp}.log"

    extra_args: list[str] = []
    if args.limit is not None:
        extra_args.extend(["--limit", str(args.limit)])

    print("=" * 72)
    print(" Europe GCC send — Czechia → Belgium (sequential)")
    print(f" Started : {utc_now()} ({local_now()} local)")
    print(f" Python  : {python_bin}")
    print(f" Log     : {log_path}")
    print(f" Wait    : {'no (skip unreadys)' if args.no_wait else 'yes (until scrape ready)'}")
    print(f" Countries ({len(countries)}): {', '.join(countries)}")
    print(" Skipped by default: Slovakia, Ireland, Poland, Austria, UK")
    print(" Tip: AC power + .command launcher (caffeinate).")
    print("=" * 72)

    if args.dry_run:
        for i, c in enumerate(countries, 1):
            st = scrape_status(c)
            if st["ready"]:
                flag = "READY"
            elif st.get("terminal"):
                flag = "SKIP"
            else:
                flag = "WAIT"
            print(
                f"  {i:2d}. {c:<16} {flag:<9} cos={st['companies']} "
                f"emails={st['emails']} | {st['reason']}"
            )
        return 0

    summary = []
    with open(log_path, "w", encoding="utf-8") as log_fh:
        log_fh.write(
            json.dumps(
                {
                    "started": utc_now(),
                    "python": python_bin,
                    "countries": countries,
                    "wait": not args.no_wait,
                    "limit": args.limit,
                },
                indent=2,
            )
            + "\n"
        )
        log_fh.flush()

        for country in countries:
            code = run_one_country(
                country,
                python_bin,
                log_fh,
                wait=not args.no_wait,
                poll_seconds=args.poll_seconds,
                max_wait_hours=args.max_wait_hours,
                extra_args=extra_args,
            )
            summary.append({"country": country, "exit": code})
            if code not in (0,) and args.stop_on_error:
                # 3 = skipped not ready — only hard-stop on real send failures if desired
                if code not in (2, 3):
                    print(
                        f"[{local_now()}] Stopping after failure in {country}",
                        flush=True,
                    )
                    break

        log_fh.write("\nSUMMARY\n")
        log_fh.write(json.dumps(summary, indent=2) + "\n")
        log_fh.write(f"finished={utc_now()}\n")

    print("\n" + "=" * 72)
    print(" Finished send chain")
    for row in summary:
        print(f"  {row['country']}: exit={row['exit']}")
    print(f" Log: {log_path}")
    print("=" * 72)
    # 2/3 are skip codes — treat as soft; only real send failures fail the process
    hard = [r for r in summary if r["exit"] not in (0, 2, 3)]
    return 1 if hard else 0


if __name__ == "__main__":
    raise SystemExit(main())
