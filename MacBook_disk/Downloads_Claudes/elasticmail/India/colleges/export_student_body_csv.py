#!/usr/bin/env python3
"""Export student_body_emails snapshot for campaign_5 CSV sending."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from student_body_csv import DEFAULT_ROLES, export_student_body_csv

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DB = Path(
    "/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db"
)
DEFAULT_CSV = PROJECT_DIR / "data" / "student_body_campaign_5.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description="Export student-body emails to campaign CSV")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--out", type=Path, default=DEFAULT_CSV)
    parser.add_argument(
        "--config",
        type=Path,
        default=PROJECT_DIR / "mail_config.json",
        help="Read source_role_tags from campaign_5 if present",
    )
    args = parser.parse_args()
    roles = list(DEFAULT_ROLES)
    if args.config.is_file():
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
        tags = ((cfg.get("campaigns") or {}).get("campaign_5") or {}).get("source_role_tags")
        if tags:
            roles = [str(t).strip() for t in tags if str(t).strip()]
    n = export_student_body_csv(args.db, args.out, roles)
    print(f"Exported {n} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
