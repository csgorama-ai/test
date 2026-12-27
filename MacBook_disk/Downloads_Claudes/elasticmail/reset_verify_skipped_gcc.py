#!/usr/bin/env python3
"""Re-open country GCC contacts skipped by Elastic verification so the next
send_emails.py run retries them under campaign.also_send_verify_results
(e.g. ["Risky"]). Cached verify results are reused, so no new API checks.

Default: verify:Risky only. Junk strings (logo@2x.png) stay skipped.

  python3 reset_verify_skipped_gcc.py --dry-run
  python3 reset_verify_skipped_gcc.py --countries Austria Ireland
  python3 reset_verify_skipped_gcc.py --verdicts Risky Unknown
"""

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ELASTICMAIL_ROOT = Path(__file__).resolve().parent

# Same as prefilter_invalid_emails.JUNK_TLDS (that module needs dnspython)
JUNK_TLDS = {
    "png", "jpg", "jpeg", "gif", "webp", "avif", "svg", "bmp", "ico", "tif", "tiff",
    "js", "css", "json", "xml", "pdf", "mp4", "webm", "woff", "woff2", "ttf", "eot",
    "php", "html", "htm", "asp", "aspx",
}
RESET_STATUS = "retry_verify"
COUNTRIES = (
    "Austria", "Belgium", "Czechia", "Denmark", "Finland", "France", "Germany", "Hungary",
    "Ireland", "Italy", "Netherlands", "Poland", "Portugal", "Romania", "Slovakia", "Spain",
    "Switzerland", "United_Kingdom",
)


def sender_running(country):
    """True when a send_emails.py process is running from this country's folder."""
    try:
        pids = subprocess.run(["pgrep", "-f", "send_emails.py"], capture_output=True, text=True).stdout.split()
        for pid in pids:
            cwd = subprocess.run(["lsof", "-a", "-d", "cwd", "-p", pid, "-Fn"], capture_output=True, text=True).stdout
            if any(line == f"n{ELASTICMAIL_ROOT / country}" for line in cwd.splitlines()):
                return True
    except FileNotFoundError:
        pass
    return False


def tracking_db(country):
    folder = ELASTICMAIL_ROOT / country
    cfg_path = folder / "mail_config.json"
    if not cfg_path.exists():
        return None
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw = ((cfg.get("tracking") or {}).get("path") or "").strip()
    return Path(raw) if raw else folder / f"{country.lower()}_gcc_sent.db"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--countries", nargs="*", default=list(COUNTRIES))
    parser.add_argument("--verdicts", nargs="*", default=["Risky"], help="Elastic results to re-open (default: Risky)")
    parser.add_argument("--dry-run", action="store_true", help="Only count rows")
    args = parser.parse_args()

    verdicts = [f"verify:{v}" for v in args.verdicts]
    where = " OR ".join("error_message = ? OR error_message LIKE ?" for _ in verdicts)
    params = [p for v in verdicts for p in (v, f"{v} %")]

    total = 0
    for country in args.countries:
        db = tracking_db(country)
        if not db or not db.exists():
            continue
        if not args.dry_run and sender_running(country):
            print(f"[{country}] send_emails.py is running there. Let it finish, then run this again.")
            continue
        conn = sqlite3.connect(str(db))
        try:
            rows = conn.execute(
                f"SELECT id, LOWER(TRIM(email)) FROM email_sent WHERE status = 'invalid' AND ({where})",
                params,
            ).fetchall()
        except sqlite3.Error:
            rows = []
        reopen = [(rid,) for rid, e in rows if e and "@" in e and e.rsplit(".", 1)[-1] not in JUNK_TLDS]
        if rows:
            print(f"[{country}] {len(rows)} skipped ({', '.join(args.verdicts)}) -> re-open {len(reopen)}")
        if reopen and not args.dry_run:
            conn.executemany(
                f"UPDATE email_sent SET status = '{RESET_STATUS}', "
                f"error_message = 'reset:' || error_message WHERE id = ?",
                reopen,
            )
            conn.commit()
        conn.close()
        total += len(reopen)

    print(f"[{'Dry run' if args.dry_run else 'Reset'}] {total} rows" +
          ("" if args.dry_run else f" -> status '{RESET_STATUS}' (eligible next run)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
