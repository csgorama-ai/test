#!/usr/bin/env python3
"""
Run DuckDuckGo company scrapes for multiple Europe countries, one after another.
Each country writes only to its own data/companies_*.db.

Default remaining set (already scraped: Poland, Austria, United_Kingdom):
  Slovakia, Czechia, Switzerland, Romania, Netherlands, Italy, Ireland,
  Hungary, Portugal, Spain, Germany, France, Finland, Denmark, Belgium

Designed for unattended overnight runs (pair with caffeinate via the .command launcher).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

SCRAPE_ROOT = Path(__file__).resolve().parent
CLAUDES_ROOT = SCRAPE_ROOT.parents[1]

# Countries already completed by the user — skipped unless --include-done.
DEFAULT_SKIP = ("Poland", "Austria", "United_Kingdom")

# Exact remaining list requested for the overnight run.
DEFAULT_REMAINING = (
    "Slovakia",
    "Czechia",
    "Switzerland",
    "Romania",
    "Netherlands",
    "Italy",
    "Ireland",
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


def resolve_python() -> str:
    venv = CLAUDES_ROOT / ".venv" / "bin" / "python"
    if venv.is_file() and os.access(venv, os.X_OK):
        return str(venv)
    return sys.executable or "python3"


def country_status(country_dir: Path) -> dict:
    db_candidates = list((country_dir / "data").glob("companies_*.db"))
    if not db_candidates:
        return {"companies": 0, "emails": 0, "queries": {}, "db": None}
    db = db_candidates[0]
    try:
        import sqlite3

        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        cur = con.cursor()
        companies = cur.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        emails = cur.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
        q = dict(
            cur.execute(
                "SELECT status, COUNT(*) FROM search_queries GROUP BY status"
            ).fetchall()
        )
        con.close()
        return {"companies": companies, "emails": emails, "queries": q, "db": str(db)}
    except Exception as exc:
        return {"companies": 0, "emails": 0, "queries": {}, "db": str(db), "error": str(exc)}


def run_one_country(
    country: str,
    python_bin: str,
    log_fh,
    *,
    workers: int | None,
) -> int:
    country_dir = SCRAPE_ROOT / country
    scrape_py = country_dir / "scrape.py"
    if not scrape_py.is_file():
        msg = f"[{utc_now()}] SKIP {country}: missing scrape.py"
        print(msg, flush=True)
        log_fh.write(msg + "\n")
        log_fh.flush()
        return 2

    before = country_status(country_dir)
    header = (
        f"\n{'=' * 72}\n"
        f"[{utc_now()}] START {country}\n"
        f"  dir={country_dir}\n"
        f"  before: companies={before.get('companies')} emails={before.get('emails')} "
        f"queries={before.get('queries')}\n"
        f"{'=' * 72}"
    )
    print(header, flush=True)
    log_fh.write(header + "\n")
    log_fh.flush()

    cmd = [python_bin, str(scrape_py)]
    if workers is not None:
        cmd.extend(["--workers", str(workers)])

    t0 = time.time()
    try:
        # Stream child output to BOTH the terminal and the master log.
        proc = subprocess.Popen(
            cmd,
            cwd=str(country_dir),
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
    after = country_status(country_dir)
    footer = (
        f"[{utc_now()}] END {country} exit={code} elapsed={elapsed / 3600:.2f}h\n"
        f"  after: companies={after.get('companies')} emails={after.get('emails')} "
        f"queries={after.get('queries')}"
    )
    print(footer, flush=True)
    log_fh.write(footer + "\n")
    log_fh.flush()
    return code


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sequential Europe country scrapes (separate DBs per country)"
    )
    parser.add_argument(
        "--countries",
        nargs="*",
        default=None,
        help="Override country folder names (default: remaining 15)",
    )
    parser.add_argument(
        "--include-done",
        action="store_true",
        help="Do not skip Poland/Austria/United_Kingdom",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Override workers for every country scrape",
    )
    parser.add_argument(
        "--stop-on-error",
        action="store_true",
        help="Stop the chain if a country scrape fails (default: continue)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the country order and exit",
    )
    args = parser.parse_args()

    countries = list(args.countries) if args.countries else list(DEFAULT_REMAINING)
    if not args.include_done:
        skip = {c.casefold() for c in DEFAULT_SKIP}
        countries = [c for c in countries if c.casefold() not in skip]

    # Keep only folders that exist
    countries = [c for c in countries if (SCRAPE_ROOT / c / "scrape.py").is_file()]

    python_bin = resolve_python()
    logs_dir = SCRAPE_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = logs_dir / f"remaining_scrape_{stamp}.log"

    print("=" * 72)
    print(" Europe remaining-country scrape (sequential, per-country DBs)")
    print(f" Started : {utc_now()}")
    print(f" Python  : {python_bin}")
    print(f" Log     : {log_path}")
    print(f" Countries ({len(countries)}): {', '.join(countries)}")
    print(" Tip: plug into AC power; lid can stay closed (use the .command launcher).")
    print("=" * 72)

    if args.dry_run:
        for i, c in enumerate(countries, 1):
            st = country_status(SCRAPE_ROOT / c)
            print(f"  {i:2d}. {c}: companies={st.get('companies')} emails={st.get('emails')} "
                  f"queries={st.get('queries')}")
        return 0

    summary = []
    with open(log_path, "w", encoding="utf-8") as log_fh:
        log_fh.write(
            json.dumps(
                {
                    "started": utc_now(),
                    "python": python_bin,
                    "countries": countries,
                    "workers": args.workers,
                },
                indent=2,
            )
            + "\n"
        )
        log_fh.flush()

        for country in countries:
            code = run_one_country(
                country, python_bin, log_fh, workers=args.workers
            )
            summary.append({"country": country, "exit": code})
            if code != 0 and args.stop_on_error:
                print(f"[{utc_now()}] Stopping after failure in {country}", flush=True)
                break

        log_fh.write("\nSUMMARY\n")
        log_fh.write(json.dumps(summary, indent=2) + "\n")
        log_fh.write(f"finished={utc_now()}\n")

    print("\n" + "=" * 72)
    print(" Finished chain")
    for row in summary:
        print(f"  {row['country']}: exit={row['exit']}")
    print(f" Log: {log_path}")
    print("=" * 72)
    # Non-zero if any country failed
    return 0 if all(r["exit"] == 0 for r in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
