#!/usr/bin/env python3
"""Dedupe student_body_emails in SQLite (one row per email) for campaign sends.

Rebuilds student_body_emails_deduped from student_body_emails. Does not alter the
scrape table (safe while find_student_body_emails is still running).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
DEFAULT_SOURCE = "student_body_emails"
DEFAULT_TARGET = "student_body_emails_deduped"

# Prefer these roles when the same email appears on multiple rows.
ROLE_PRIORITY = {
    "placement_cell": 0,
    "e_cell": 1,
    "student_council": 2,
    "students_union": 3,
    "sac": 4,
    "other": 9,
}


def _connect(db_path: Path, timeout: float = 120.0) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
    return conn


def resolve_db(config_path: Path) -> Path:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    raw = ((cfg.get("database") or {}).get("path") or "").strip()
    if not raw:
        raise SystemExit("Set database.path in mail_config.json")
    return Path(raw)


def resolve_roles(config_path: Path, campaign: str) -> list[str]:
    if not config_path.is_file():
        return []
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    active = (campaign or cfg.get("active_campaign") or "").strip()
    tags = ((cfg.get("campaigns") or {}).get(active) or {}).get("source_role_tags") or []
    return [str(t).strip() for t in tags if str(t).strip()]


def dedupe_sqlite(
    db_path: Path,
    *,
    source_table: str = DEFAULT_SOURCE,
    target_table: str = DEFAULT_TARGET,
    role_tags: list[str] | None = None,
    max_email_college_count: int = 8,
    dry_run: bool = False,
) -> dict[str, int]:
    last_err: Exception | None = None
    for attempt in range(1, 8):
        try:
            return _dedupe_sqlite_once(
                db_path,
                source_table=source_table,
                target_table=target_table,
                role_tags=role_tags,
                max_email_college_count=max_email_college_count,
                dry_run=dry_run,
            )
        except sqlite3.OperationalError as e:
            last_err = e
            if "locked" not in str(e).lower() or attempt == 7:
                raise
            time.sleep(min(2 * attempt, 15))
    raise last_err  # type: ignore[misc]


def _dedupe_sqlite_once(
    db_path: Path,
    *,
    source_table: str,
    target_table: str,
    role_tags: list[str] | None,
    max_email_college_count: int,
    dry_run: bool,
) -> dict[str, int]:
    conn = _connect(db_path)
    try:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if source_table not in tables:
            raise SystemExit(f"Source table '{source_table}' not found in {db_path}")

        role_filter = ""
        params: list = []
        if role_tags:
            role_filter = f" AND role_tag IN ({','.join('?' * len(role_tags))})"
            params = list(role_tags)

        input_rows = conn.execute(
            f"SELECT COUNT(*) FROM {source_table} "
            f"WHERE email IS NOT NULL AND TRIM(email) != ''{role_filter}",
            params,
        ).fetchone()[0]

        junk = set()
        if max_email_college_count and max_email_college_count > 0:
            junk = {
                (r[0] or "").strip().lower()
                for r in conn.execute(
                    f"""
                    SELECT LOWER(TRIM(email))
                    FROM {source_table}
                    WHERE email IS NOT NULL AND TRIM(email) != ''
                    GROUP BY LOWER(TRIM(email))
                    HAVING COUNT(DISTINCT aishe_code) > ?
                    """,
                    (int(max_email_college_count),),
                )
                if (r[0] or "").strip()
            }

        rows = conn.execute(
            f"""
            SELECT id, aishe_code, college_name, email, role_tag,
                   source_url, search_query, result_title, found_at
            FROM {source_table}
            WHERE email IS NOT NULL AND TRIM(email) != ''{role_filter}
            ORDER BY id ASC
            """,
            params,
        ).fetchall()

        best: dict[str, sqlite3.Row] = {}
        dropped_junk = 0
        for r in rows:
            email = (r["email"] or "").strip().lower()
            if not email:
                continue
            if email in junk:
                dropped_junk += 1
                continue
            prev = best.get(email)
            if prev is None:
                best[email] = r
                continue
            prev_rank = ROLE_PRIORITY.get((prev["role_tag"] or "").strip(), 8)
            cur_rank = ROLE_PRIORITY.get((r["role_tag"] or "").strip(), 8)
            if cur_rank < prev_rank:
                best[email] = r
            # else keep earlier (lower id) row

        kept = list(best.values())
        stats = {
            "input_rows": int(input_rows),
            "kept_rows": len(kept),
            "dropped_duplicate": max(0, len(rows) - dropped_junk - len(kept)),
            "dropped_junk": dropped_junk,
            "junk_emails": len(junk),
        }

        if dry_run:
            return stats

        conn.execute(f"DROP TABLE IF EXISTS {target_table}")
        conn.execute(
            f"""
            CREATE TABLE {target_table} (
                id INTEGER PRIMARY KEY,
                aishe_code TEXT NOT NULL,
                college_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                role_tag TEXT NOT NULL,
                source_url TEXT,
                search_query TEXT,
                result_title TEXT,
                found_at TEXT
            )
            """
        )
        conn.executemany(
            f"""
            INSERT INTO {target_table}
                (id, aishe_code, college_name, email, role_tag,
                 source_url, search_query, result_title, found_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    r["id"],
                    r["aishe_code"],
                    r["college_name"],
                    (r["email"] or "").strip().lower(),
                    r["role_tag"],
                    r["source_url"],
                    r["search_query"],
                    r["result_title"],
                    r["found_at"],
                )
                for r in kept
            ],
        )
        conn.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{target_table}_role ON {target_table}(role_tag)"
        )
        conn.commit()
        return stats
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dedupe student_body_emails in SQLite (one row per email)"
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--campaign", default="campaign_5")
    parser.add_argument("--db", type=Path, default=None, help="Override database.path")
    parser.add_argument("--source-table", default=DEFAULT_SOURCE)
    parser.add_argument("--target-table", default=DEFAULT_TARGET)
    parser.add_argument(
        "--max-colleges",
        type=int,
        default=8,
        help="Drop emails appearing on more than N colleges (junk); 0 disables",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report counts only; do not write the deduped table",
    )
    args = parser.parse_args()

    db_path = args.db or resolve_db(args.config)
    if not db_path.is_file():
        raise SystemExit(f"Database not found: {db_path}")
    roles = resolve_roles(args.config, args.campaign)

    stats = dedupe_sqlite(
        db_path,
        source_table=args.source_table,
        target_table=args.target_table,
        role_tags=roles or None,
        max_email_college_count=args.max_colleges,
        dry_run=args.dry_run,
    )
    mode = "DRY RUN" if args.dry_run else "WROTE"
    print(f"[{mode}] {db_path}")
    print(f"  source: {args.source_table} -> target: {args.target_table}")
    if roles:
        print(f"  roles:  {', '.join(roles)}")
    print(
        f"  rows {stats['input_rows']} -> {stats['kept_rows']} unique "
        f"(dropped {stats['dropped_duplicate']} duplicates, "
        f"{stats['dropped_junk']} junk row hits)"
    )
    print(f"  junk emails (>{args.max_colleges} colleges): {stats['junk_emails']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
