#!/usr/bin/env python3
"""Remove non-staffing legacy rows from staffing_usa.db."""

from __future__ import annotations

import argparse
import json

from .staffing_db import StaffingDB


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean non-staffing data from staffing_usa.db")
    parser.add_argument("--dry-run", action="store_true", help="Report only; do not delete")
    args = parser.parse_args()

    db = StaffingDB()
    try:
        stats = db.cleanup_non_staffing_data(dry_run=args.dry_run)
        print(json.dumps(stats, indent=2))
        if stats.get("removed_domains"):
            print("\nRemoved domains:")
            for domain in stats["removed_domains"]:
                print(f"  - {domain}")
        summary = db.summary()
        print("\nAfter cleanup:")
        print(f"  companies: {summary.get('companies_total', 0)}")
        print(f"  google: {summary.get('companies_google', 0)}")
        print(f"  dice: {summary.get('companies_dice', 0)}")
        print(f"  emails: {summary.get('emails_found', 0)}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
