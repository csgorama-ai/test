#!/usr/bin/env python3
"""
Validate unvalidated college emails via Apify (zeroclone) in large batches.

Use before your Apify plan expires to burn through remaining quota and build
the send backlog in aishe_colleges.db.

Examples:
  python validate_all_emails.py --status
  python validate_all_emails.py --per-cycle 1000 --max-total 5000
  python validate_all_emails.py --loop
  python validate_all_emails.py --loop --per-cycle 2000
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from college_emails import init_email_tables, migrate_send_tracking_columns
from send_college_emails import (
    DEFAULT_CONFIG,
    SCRIPT_DIR,
    connect_db,
    db_commit,
    fetch_unvalidated_unsent,
    load_config,
    load_pipeline_config,
    resolve_path,
    setup_zeroclone_imports,
    validate_and_store_per_batch,
)

logger = logging.getLogger("validate_all_emails")


def setup_logging(log_dir: Path) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"validate_all_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    logger.info("Log file: %s", log_file)
    return log_file


def count_validation_stats(conn) -> dict:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN validation_result IS NULL AND is_sent = 0 THEN 1 ELSE 0 END) AS pending,
            SUM(CASE WHEN validation_result IS NOT NULL THEN 1 ELSE 0 END) AS validated,
            SUM(CASE WHEN is_sent = 0 AND lower(trim(validation_result)) IN ('ok','valid','deliverable','good') THEN 1 ELSE 0 END) AS sendable
        FROM college_generic_emails
        """
    ).fetchone()
    return {
        "total": int(row[0] or 0),
        "pending": int(row[1] or 0),
        "validated": int(row[2] or 0),
        "sendable": int(row[3] or 0),
    }


def print_status(conn) -> None:
    stats = count_validation_stats(conn)
    print()
    print("=" * 62)
    print("AISHE email validation status")
    print("=" * 62)
    print(f"Total in database:     {stats['total']:,}")
    print(f"Pending validation:    {stats['pending']:,}")
    print(f"Already validated:     {stats['validated']:,}")
    print(f"Sendable (unsent):     {stats['sendable']:,}")
    print("=" * 62)
    print()


def run_validation_cycle(
    conn,
    *,
    emails: list[str],
    provider_config: Path,
    batch_size: int,
    batch_sleep_seconds: float,
) -> tuple[int, int, bool, str]:
    """Returns (sendable, invalid_other, completed, error_message)."""
    from validate_emails import summarize_result

    if not emails:
        return 0, 0, True, ""

    return validate_and_store_per_batch(
        conn,
        emails,
        provider_config=provider_config,
        batch_size=batch_size,
        summarize_result=summarize_result,
        batch_sleep_seconds=batch_sleep_seconds,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bulk-validate college emails via Apify until quota or backlog is done.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print validation counts and exit.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Keep running cycles until pending=0, --max-total reached, or Apify quota error.",
    )
    parser.add_argument(
        "--per-cycle",
        type=int,
        default=None,
        help="Emails to validate per cycle (default: validation_bulk_per_cycle in pipeline config).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Apify actor batch size (default: validation_batch_size in pipeline config).",
    )
    parser.add_argument(
        "--max-total",
        type=int,
        default=None,
        help="Stop after this many validations in this session (0 = unlimited).",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=None,
        help="Seconds to pause between cycles (default: validation_bulk_sleep_seconds).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would run without calling Apify.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = args.config.resolve()
    if not config_path.is_file():
        logger.error("Config not found: %s", config_path)
        return 1

    mail_config = load_config(config_path)
    pipeline = load_pipeline_config(mail_config)
    db_path = resolve_path(SCRIPT_DIR, mail_config.get("database", "aishe_colleges.db"))
    if not db_path.is_file():
        logger.error("Database not found: %s", db_path)
        return 1

    conn = connect_db(db_path)
    init_email_tables(conn)
    migrate_send_tracking_columns(conn)
    db_commit(conn)

    if args.status:
        print_status(conn)
        conn.close()
        return 0

    setup_logging(SCRIPT_DIR / "logs")

    per_cycle = args.per_cycle
    if per_cycle is None:
        per_cycle = int(pipeline.get("validation_bulk_per_cycle", 1000))
    batch_size = args.batch_size
    if batch_size is None:
        batch_size = int(pipeline.get("validation_batch_size", 200))
    batch_sleep_seconds = float(pipeline.get("validation_batch_sleep_seconds", 75))
    max_total = args.max_total
    if max_total is None:
        max_total = int(pipeline.get("validation_bulk_max_total", 0))
    sleep_sec = args.sleep
    if sleep_sec is None:
        sleep_sec = float(pipeline.get("validation_bulk_sleep_seconds", 5))

    if per_cycle < 1:
        logger.error("--per-cycle must be at least 1.")
        conn.close()
        return 1
    if batch_size < 1:
        logger.error("--batch-size must be at least 1.")
        conn.close()
        return 1

    zeroclone_dir = resolve_path(SCRIPT_DIR, mail_config["zeroclone_dir"])
    provider_config = resolve_path(SCRIPT_DIR, mail_config["apify_provider_config"])
    setup_zeroclone_imports(zeroclone_dir)

    stats = count_validation_stats(conn)
    logger.info(
        "Bulk validation start — pending %s | per_cycle %s | batch_size %s | batch_sleep %ss | max_total %s",
        f"{stats['pending']:,}",
        per_cycle,
        batch_size,
        batch_sleep_seconds,
        max_total or "unlimited",
    )
    print_status(conn)

    if stats["pending"] == 0:
        logger.info("Nothing left to validate.")
        conn.close()
        return 0

    if args.dry_run:
        cycles = (stats["pending"] + per_cycle - 1) // per_cycle
        cap = f", stopping at {max_total}" if max_total else ""
        logger.info(
            "[dry-run] Would run ~%s cycle(s) of up to %s emails%s.",
            cycles,
            per_cycle,
            cap,
        )
        conn.close()
        return 0

    session_validated = 0
    session_sendable = 0
    session_invalid = 0
    cycle = 0
    quota_stop = False

    while True:
        if max_total and session_validated >= max_total:
            logger.info("Reached session cap --max-total %s.", max_total)
            break

        remaining_cap = per_cycle
        if max_total:
            remaining_cap = min(remaining_cap, max_total - session_validated)
        if remaining_cap <= 0:
            break

        rows = fetch_unvalidated_unsent(conn, remaining_cap)
        if not rows:
            logger.info("No unvalidated emails left.")
            break

        cycle += 1
        emails = [row["email"] for row in rows]
        logger.info("Cycle %s — validating %s email(s)...", cycle, len(emails))

        ok, invalid, completed, err = run_validation_cycle(
            conn,
            emails=emails,
            provider_config=provider_config,
            batch_size=batch_size,
            batch_sleep_seconds=batch_sleep_seconds,
        )
        session_validated += ok + invalid
        session_sendable += ok
        session_invalid += invalid

        stats = count_validation_stats(conn)
        logger.info(
            "Cycle %s done — sendable +%s | invalid/other +%s | session %s validated | "
            "pending %s | sendable queue %s",
            cycle,
            ok,
            invalid,
            session_validated,
            f"{stats['pending']:,}",
            stats["sendable"],
        )

        if err and not completed:
            logger.error("Apify stopped early: %s", err)
            if "quota" in err.lower() or "limit" in err.lower() or "credit" in err.lower():
                quota_stop = True
            break

        if not args.loop:
            break

        if stats["pending"] == 0:
            logger.info("All emails validated.")
            break

        if max_total and session_validated >= max_total:
            break

        if sleep_sec > 0:
            logger.info("Sleeping %s seconds before next cycle...", sleep_sec)
            print(
                f"\nCycle {cycle} complete. Starting next cycle in {sleep_sec:.0f} seconds — "
                "please wait...\n",
                flush=True,
            )
            time.sleep(sleep_sec)

    print()
    print("=" * 62)
    print("Bulk validation session summary")
    print("=" * 62)
    print(f"Cycles run:            {cycle}")
    print(f"Validated this run:    {session_validated:,}")
    print(f"  → sendable:          {session_sendable:,}")
    print(f"  → invalid/other:     {session_invalid:,}")
    if quota_stop:
        print("Stopped:             Apify quota/limit reached")
    stats = count_validation_stats(conn)
    print(f"Still pending:         {stats['pending']:,}")
    print(f"Sendable queue now:    {stats['sendable']:,}")
    print("=" * 62)
    print()

    conn.close()
    return 2 if quota_stop else 0


if __name__ == "__main__":
    raise SystemExit(main())
