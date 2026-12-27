"""
Build generic role emails from each college web_url domain.

Roles: placement, tpo, registrar, vc, director, principal, admin, info

  python populate_generic_emails.py
  python populate_generic_emails.py --limit 100
  python populate_generic_emails.py --rebuild
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from college_emails import GENERIC_ROLES, init_email_tables, populate_generic_emails

DEFAULT_DB = Path(__file__).resolve().parent / "aishe_colleges.db"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Populate college_generic_emails from colleges.web_url domains."
    )
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    p.add_argument("--limit", type=int, default=None, metavar="N", help="Only first N colleges")
    p.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete existing generic email rows, then repopulate.",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    db_path = args.db.resolve()

    if not db_path.is_file():
        print(f"Database not found: {db_path}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(db_path)
    init_email_tables(conn)

    if args.rebuild:
        conn.execute("DELETE FROM college_generic_emails")
        conn.commit()
        print("Cleared college_generic_emails.")

    seen, with_domain, inserted = populate_generic_emails(
        conn,
        limit=args.limit,
        only_missing=not args.rebuild,
    )
    total = conn.execute("SELECT COUNT(*) FROM college_generic_emails").fetchone()[0]
    conn.close()

    print(f"Colleges scanned: {seen}")
    print(f"Colleges with parseable domain: {with_domain}")
    print(f"New email rows inserted: {inserted}")
    print(f"Total rows in college_generic_emails: {total}")
    print(f"Roles per college: {', '.join(GENERIC_ROLES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
