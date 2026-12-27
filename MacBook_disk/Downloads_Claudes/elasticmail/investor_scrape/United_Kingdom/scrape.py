#!/usr/bin/env python3
"""United Kingdom investors: city × investor type search → investor websites → emails.

Own database: data/investors_india.db (investors only).
List queries already finished stay finished. This run only adds search queries.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

COUNTRY_DIR = Path(__file__).resolve().parent
ROOT = COUNTRY_DIR.parents[1] / "europe_company_scrape"   # shared scrape engine lives there
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.scrape_engine import run_scrape  # noqa: E402


def main():
    parser = argparse.ArgumentParser(
        description="Scrape India employers + emails (city × industry)"
    )
    parser.add_argument("--config", default=str(COUNTRY_DIR / "config.json"))
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    run_scrape(
        cfg,
        COUNTRY_DIR,
        workers=args.workers,
        init_only=args.init_only,
        status_only=args.status,
    )


if __name__ == "__main__":
    main()
