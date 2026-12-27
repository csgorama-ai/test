#!/usr/bin/env python3
"""Re-open college contacts skipped by Elastic verification (verify:Unknown /
verify:Risky, all domains) so the next --no-verify run sends to them.

Addresses Elastic rated verify:Invalid stay skipped unless --include-invalid.
Before re-opening, the same pre-filter used for the GCC lists is applied:
junk strings (logo@2x.png) and domains that do not exist / accept no mail
(confirmed with Google + Cloudflare DNS) are left as invalid.
"""

import argparse
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reset_gmail_unknown import sender_running
from send_emails import load_config, resolve_db_path

ELASTICMAIL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ELASTICMAIL_ROOT))

from prefilter_invalid_emails import DNS_WORKERS, JUNK_TLDS, check_domain  # noqa: E402

RESET_STATUS = "retry_unknown"
SKIPPED_VERDICTS = ("verify:Unknown", "verify:Risky")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=None)
    parser.add_argument("--dry-run", action="store_true", help="Only count rows")
    parser.add_argument(
        "--include-invalid",
        action="store_true",
        help="Also re-open addresses Elastic rated verify:Invalid",
    )
    args = parser.parse_args()

    verdicts = SKIPPED_VERDICTS + (("verify:Invalid",) if args.include_invalid else ())
    where = " OR ".join(
        "error_message = ? OR error_message LIKE ?" for _ in verdicts
    )
    params = [p for v in verdicts for p in (v, f"{v}:%")]

    cfg, _ = load_config(args.config)
    db_path = resolve_db_path(cfg)
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            f"SELECT id, LOWER(TRIM(email)) FROM email_sent "
            f"WHERE status = 'invalid' AND ({where})",
            params,
        ).fetchall()
        print(f"[Database] {db_path}")
        print(f"[Found]    {len(rows)} rows skipped by Elastic ({', '.join(verdicts)})")
        if not rows:
            return 0

        junk = {e for _, e in rows if e.rsplit(".", 1)[-1] in JUNK_TLDS}
        domains = sorted({e.split("@", 1)[1] for _, e in rows if e not in junk and "@" in e})
        print(f"[DNS]      checking {len(domains)} domains ({DNS_WORKERS} parallel)...")
        with ThreadPoolExecutor(DNS_WORKERS) as ex:
            status = dict(zip(domains, ex.map(check_domain, domains)))
        dead = {d for d, s in status.items() if s in ("no_domain", "no_mail_server")}
        reopen = [
            (rid,) for rid, e in rows
            if e not in junk and "@" in e and e.split("@", 1)[1] not in dead
        ]
        print(f"[Kept out] {len(junk)} junk, {len(rows) - len(junk) - len(reopen)} dead-domain addresses")
        print(f"[Re-open]  {len(reopen)} rows")

        if args.dry_run:
            print("[Dry run]  nothing written")
            return 0
        if sender_running():
            print("[Stop]     send_emails.py is running. Let it finish, then run this again.")
            return 1
        conn.executemany(
            f"UPDATE email_sent SET status = '{RESET_STATUS}', "
            f"error_message = 'reset:' || error_message WHERE id = ?",
            reopen,
        )
        conn.commit()
        print(f"[Reset]    {len(reopen)} rows -> status '{RESET_STATUS}' (eligible next run)")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
