#!/usr/bin/env python3
"""Part 1 — Scrape NEW India employers (websites + emails + phone numbers).

City × industry / list search → company sites → emails AND phones.
Writes into data/companies_india.db (same Internsafar / PlacementHub DB).
Skips domains already in the DB (skip_known_domains). Companies discovered
here get phones immediately and are marked done in phone_scrape_queue.

For phones on employers already in the DB, use scrape_phones.py (Part 2).

    python3 scrape_new_with_phones.py
    python3 scrape_new_with_phones.py --workers 1
    python3 scrape_new_with_phones.py --status
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

COUNTRY_DIR = Path(__file__).resolve().parent
ROOT = COUNTRY_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.scrape_engine import run_scrape  # noqa: E402

DEFAULT_CONFIG = COUNTRY_DIR / "config_new_with_phones.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    crawl = cfg.setdefault("crawl", {})
    crawl["collect_phones"] = True

    run_scrape(
        cfg,
        COUNTRY_DIR,
        workers=args.workers,
        init_only=args.init_only,
        status_only=args.status,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
