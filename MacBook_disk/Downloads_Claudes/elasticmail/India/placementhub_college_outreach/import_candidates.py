#!/usr/bin/env python3
"""
Build data/candidates.db from Google Forms CSV exports in data/csv/.

Schemas differ across forms; only name + email are kept. Email is taken from
an Email* column when valid, otherwise from Username (Google respondent email).
Re-running is safe: recipients are upserted by normalized email.
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_DIR = PROJECT_DIR / "data" / "csv"
DEFAULT_DB = PROJECT_DIR / "data" / "candidates.db"

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recipients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL COLLATE NOCASE,
            name TEXT,
            source_files TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(email)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_recipients_email ON recipients(email)"
    )
    conn.commit()
    return conn


def normalize_email(raw: str) -> str:
    """Lowercase, strip, and fix common form typos (comma instead of dot)."""
    e = (raw or "").strip().lower().strip(".,;: ")
    if not e:
        return ""
    # e.g. 02fe23bcs431@kletech,ac,in  -> kletech.ac.in
    if "@" in e and "," in e.split("@", 1)[1]:
        local, domain = e.split("@", 1)
        e = f"{local}@{domain.replace(',', '.')}"
    e = e.replace(" ", "")
    if not EMAIL_RE.match(e):
        return ""
    return e


def pick_email(row: dict) -> str:
    email_cols = [k for k in row if "email" in (k or "").lower()]
    for col in email_cols:
        e = normalize_email(row.get(col) or "")
        if e:
            return e
    for col in row:
        if (col or "").strip().lower() == "username":
            e = normalize_email(row.get(col) or "")
            if e:
                return e
    return ""


def pick_name(row: dict) -> str:
    for col in row:
        if (col or "").strip().lower() == "name":
            return " ".join((row.get(col) or "").split())
    return ""


def read_csv_rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def import_csvs(csv_dir: Path, db_path: Path) -> dict:
    csv_files = sorted(csv_dir.glob("*.csv"))
    if not csv_files:
        raise SystemExit(f"No CSV files in {csv_dir}")

    # email -> {name, sources:set}
    people: dict[str, dict] = {}
    stats = {
        "files": 0,
        "rows": 0,
        "skipped_no_email": 0,
        "unique_emails": 0,
        "with_name": 0,
        "without_name": 0,
    }

    for path in csv_files:
        stats["files"] += 1
        rows = read_csv_rows(path)
        for row in rows:
            stats["rows"] += 1
            email = pick_email(row)
            if not email:
                stats["skipped_no_email"] += 1
                continue
            name = pick_name(row)
            entry = people.setdefault(email, {"name": "", "sources": set()})
            entry["sources"].add(path.name)
            if name and (not entry["name"] or len(name) > len(entry["name"])):
                entry["name"] = name

    conn = init_db(db_path)
    inserted = updated = 0
    try:
        for email, entry in people.items():
            name = entry["name"] or None
            sources = ", ".join(sorted(entry["sources"]))
            cur = conn.execute(
                "SELECT id, name, source_files FROM recipients WHERE email = ? COLLATE NOCASE",
                (email,),
            )
            existing = cur.fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO recipients (email, name, source_files) VALUES (?, ?, ?)",
                    (email, name, sources),
                )
                inserted += 1
            else:
                # Prefer a non-empty name; merge source file lists
                old_name = existing[1] or ""
                new_name = name or old_name
                if name and old_name and len(old_name) >= len(name):
                    new_name = old_name
                old_sources = {
                    s.strip() for s in (existing[2] or "").split(",") if s.strip()
                }
                merged = ", ".join(sorted(old_sources | entry["sources"]))
                conn.execute(
                    """
                    UPDATE recipients
                    SET name = ?, source_files = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (new_name or None, merged, existing[0]),
                )
                updated += 1
        conn.commit()
    finally:
        conn.close()

    stats["unique_emails"] = len(people)
    stats["with_name"] = sum(1 for e in people.values() if e["name"])
    stats["without_name"] = stats["unique_emails"] - stats["with_name"]
    stats["inserted"] = inserted
    stats["updated"] = updated
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import name/email from candidate CSVs into SQLite"
    )
    parser.add_argument("--csv-dir", type=Path, default=DEFAULT_CSV_DIR)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()
    if not args.csv_dir.is_dir():
        raise SystemExit(f"CSV dir not found: {args.csv_dir}")

    stats = import_csvs(args.csv_dir, args.db)
    print(f"DB: {args.db}")
    print(
        f"files={stats['files']} rows={stats['rows']} "
        f"skipped_no_email={stats['skipped_no_email']}"
    )
    print(
        f"unique_emails={stats['unique_emails']} "
        f"with_name={stats['with_name']} without_name={stats['without_name']}"
    )
    print(f"inserted={stats['inserted']} updated={stats['updated']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
