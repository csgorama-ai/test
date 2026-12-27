#!/usr/bin/env python3
"""Role pipeline: scrape (all cycles) → enrich LinkedIn guest HTML → send.

Goal: net several email-ready posts per run (similar to manual mobile
scraping). Search engines do not expose full post text / emails; volume of
LinkedIn post URLs + guest enrich is what produces sendable hits.

Usage:
  .../python -u roles/run_scrape_enrich_send.py --headed
  .../python -u roles/run_scrape_enrich_send.py --headed --dry-run
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
POSTS = DIR / "data" / "role_scraped_posts.json"
PYTHON = sys.executable
sys.path.insert(0, str(ROOT / "shared"))


def run(script: Path, extra: list[str]) -> int:
    cmd = [PYTHON, "-u", str(script), *extra]
    print(f"\n>>> {' '.join(cmd)}\n")
    return subprocess.run(cmd, cwd=str(script.parent)).returncode


def main() -> None:
    ap = argparse.ArgumentParser(description="Roles: scrape → enrich → send")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--one-cycle",
        action="store_true",
        help="Only next cycle (default: --all-cycles for more email hits)",
    )
    ap.add_argument("--engine", help="Force one engine (default: brave,yahoo)")
    ap.add_argument("--limit", type=int, help="Send cap")
    ap.add_argument("--skip-scrape", action="store_true")
    ap.add_argument("--skip-enrich", action="store_true")
    ap.add_argument("--skip-send", action="store_true")
    args = ap.parse_args()

    if not args.skip_scrape:
        scrape_args: list[str] = []
        if not args.one_cycle:
            scrape_args.append("--all-cycles")
        if args.headed:
            scrape_args.append("--headed")
        if args.dry_run:
            scrape_args.append("--dry-run")
        if args.engine:
            scrape_args.extend(["--engine", args.engine])
        rc = run(DIR / "scrape_hiring_by_role.py", scrape_args)
        if rc != 0:
            print(f"Scrape exited {rc}; continuing.")

    if not args.skip_enrich and not args.dry_run:
        rc = run(
            ROOT / "profiles" / "enrich_posts_linkedin.py",
            ["--posts", str(POSTS)],
        )
        if rc != 0:
            print(f"Enrich exited {rc}; continuing to send.")

    if not args.skip_send:
        send_args = ["--posts", str(POSTS)]
        if args.dry_run:
            send_args.append("--dry-run")
        if args.limit is not None:
            send_args.extend(["--limit", str(args.limit)])
        rc = run(ROOT / "profiles" / "send_job_applications.py", send_args)
        from summary_table import print_summary

        print_summary(
            "ROLES COMBINED RUN",
            [
                ("Scrape", "skipped" if args.skip_scrape else "done"),
                ("Enrich", "skipped" if args.skip_enrich or args.dry_run else "done"),
                ("Send", "skipped" if args.skip_send else "done"),
                ("Send exit", rc),
                ("Posts file", str(POSTS)),
            ],
            note="Expect ~1 email per ~5–6 enriched posts; use --all-cycles "
            "(default here) so volume can net ~4–5 sendable hits like manual.",
        )
        raise SystemExit(rc)


if __name__ == "__main__":
    main()
