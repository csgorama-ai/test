#!/usr/bin/env python3
"""Re-open employer contacts previously skipped as verify:Unknown.

They become eligible again on the next send run, get re-verified by Elastic, and
are sent only when the result is Valid (Risky / Invalid stay skipped).
"""

import argparse
import sqlite3
import subprocess
import sys

import send_emails
from send_emails import load_config, resolve_tracking_db

RESET_STATUS = "retry_unknown"

WHERE_SQL = """
    status = 'invalid'
    AND (error_message = 'verify:Unknown' OR error_message LIKE 'verify:Unknown:%')
    AND sent_at >= ?
"""


def sender_running():
    try:
        out = subprocess.run(
            ["pgrep", "-f", "send_emails.py"], capture_output=True, text=True
        )
        return bool(out.stdout.strip())
    except FileNotFoundError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=None)
    parser.add_argument("--since", default="2026-10-13",
                        help="Only rows skipped on/after this date (default: campaign 3 start)")
    parser.add_argument("--dry-run", action="store_true", help="Only count rows")
    args = parser.parse_args()

    cfg, _ = load_config(args.config)
    db_path = resolve_tracking_db(cfg)
    table = send_emails.TRACKING_TABLE
    conn = sqlite3.connect(str(db_path))
    try:
        n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {WHERE_SQL}", (args.since,)).fetchone()[0]
        print(f"[Database] {db_path} | table {table} | since {args.since}")
        print(f"[Found]    {n} rows marked invalid with verify:Unknown")
        if args.dry_run or n == 0:
            return 0
        if sender_running():
            print("[Stop]     send_emails.py is running. Let it finish, then run this again.")
            return 1
        cur = conn.execute(
            f"UPDATE {table} SET status = ?, error_message = 'reset:verify_unknown' WHERE {WHERE_SQL}",
            (RESET_STATUS, args.since),
        )
        conn.commit()
        print(f"[Reset]    {cur.rowcount} rows -> status '{RESET_STATUS}' (eligible next run)")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
