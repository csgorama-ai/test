#!/usr/bin/env python3
"""After student-body scrape finishes: merge campaign_5 CSV tracking into faculty_emails.db."""

from __future__ import annotations

import argparse
from pathlib import Path

from student_body_csv import import_csv_tracking_to_db

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DB = Path(
    "/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db"
)
DEFAULT_CSV = PROJECT_DIR / "data" / "student_body_campaign_5.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description="Import campaign_5 CSV tracking into SQLite")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--table", default="email_sent_campaign_5")
    args = parser.parse_args()
    if not args.csv.is_file():
        raise SystemExit(f"CSV not found: {args.csv}")
    stats = import_csv_tracking_to_db(args.csv, args.db, tracking_table=args.table)
    print(
        f"Imported into {args.table}: "
        f"inserted={stats['inserted']} updated={stats['updated']} skipped={stats['skipped']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
