#!/usr/bin/env python3
"""Cross-sender duplicate guard for the GCC campaign.

Each GCC sender only checks its own tracker, so an address sent by one sender
(country GCC, employers_international, UK / US H1B) can be picked up again by
another. This copies every address with status 'sent' in any GCC tracker into
shared_do_not_email.db (reason 'already_sent_gcc'), which all of them skip.

Run it before each sender (the no-verify launchers do this automatically).
"""

import argparse
import glob
import sqlite3
import sys
from pathlib import Path

ELASTICMAIL_ROOT = Path(__file__).resolve().parent
CLAUDES_ROOT = ELASTICMAIL_ROOT.parent
sys.path.insert(0, str(ELASTICMAIL_ROOT))

from do_not_email import init_do_not_email_db, load_do_not_email_set  # noqa: E402

REASON = "already_sent_gcc"


def gcc_tracker_dbs():
    return (
        glob.glob(str(ELASTICMAIL_ROOT / "*/*_gcc_sent.db"))
        + glob.glob(str(ELASTICMAIL_ROOT / "*/*/*_gcc_sent.db"))
        + glob.glob(str(ELASTICMAIL_ROOT / "employers_international/international_sent.db"))
        + glob.glob(str(CLAUDES_ROOT / "Jobs/GovData_*/data/*.db"))
    )


def has_table(conn, name):
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def load_sent():
    """email -> tracker label, for every address with status 'sent'."""
    sent = {}
    for db in sorted(gcc_tracker_dbs()):
        conn = sqlite3.connect(db)
        try:
            if not has_table(conn, "email_sent"):
                continue
            label = Path(db).name
            for (e,) in conn.execute(
                "SELECT LOWER(TRIM(email)) FROM email_sent "
                "WHERE LOWER(COALESCE(status, '')) = 'sent'"
            ):
                if e and e not in sent:
                    sent[e] = label
        finally:
            conn.close()
    return sent


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Only count; do not write")
    args = parser.parse_args()

    db_path = init_do_not_email_db()
    blocked = load_do_not_email_set()
    sent = load_sent()
    new = {e: label for e, label in sent.items() if e not in blocked}
    print(f"[Sent]     {len(sent)} unique addresses already sent across GCC trackers")
    print(f"[New]      {len(new)} not yet on the shared do-not-email list")

    if args.dry_run or not new:
        if args.dry_run:
            print("[Dry run]  nothing written")
        return 0

    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.executemany(
            "INSERT OR IGNORE INTO do_not_email (email, reason, source_file, notes) VALUES (?, ?, ?, ?)",
            [(e, REASON, label, "") for e, label in new.items()],
        )
        conn.commit()
        print(f"[Saved]    {cur.rowcount} rows -> {db_path} (reason '{REASON}')")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
