#!/usr/bin/env python3
"""Poland: city × industry DuckDuckGo scrape → company websites → emails."""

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


def main():
    parser = argparse.ArgumentParser(
        description="Scrape Polish companies + emails via DuckDuckGo (city × industry)"
    )
    parser.add_argument(
        "--config",
        default=str(COUNTRY_DIR / "config.json"),
        help="Path to config.json",
    )
    parser.add_argument("--workers", type=int, default=None, help="Override worker count")
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Seed search_queries table and exit",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print DB counts and exit",
    )
    args = parser.parse_args()

    cfg_path = Path(args.config)
    with open(cfg_path, "r", encoding="utf-8") as f:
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
