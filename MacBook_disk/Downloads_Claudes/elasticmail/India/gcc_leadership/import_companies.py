#!/usr/bin/env python3
"""
Import companies already present in India into the campaign database.

Reads an .xlsx / .csv with columns (case-insensitive, any order):
  Company_Mentioned | Company | Company_Name   -> company name   (required)
  Website | URL                                -> website
  Emails | Email                               -> one or more emails (; , space or newline)
Any other text column (e.g. Tweet) is kept as source_note.

Re-running is safe: companies are matched by name, new emails are appended,
existing rows are never duplicated. Add future companies by importing a new
sheet or re-importing the same sheet after adding rows.

DB: data/gcc_companies_india.db  (tables: companies, emails)
"""

import argparse
import csv
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlparse

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DB = PROJECT_DIR / "data" / "gcc_companies_india.db"
DEFAULT_FILE = Path("/Users/sandeepjain/Downloads/gcc_companies.xlsx")

COMPANY_HEADERS = ("company_mentioned", "company", "company_name", "name")
WEBSITE_HEADERS = ("website", "url", "web", "site")
EMAIL_HEADERS = ("emails", "email", "email_ids", "email_id")
NOTE_HEADERS = ("tweet", "note", "notes", "source", "description")

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
SECOND_LEVEL = {"co", "com", "org", "net", "ac", "gov", "edu", "ltd", "plc"}


def init_db(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            name_key TEXT UNIQUE,
            website TEXT,
            domain_core TEXT,
            source_file TEXT,
            source_note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            matches_domain INTEGER DEFAULT 0,
            source_file TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, email)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_emails_company ON emails(company_id)")
    conn.commit()
    return conn


def name_key(name):
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def domain_core(website):
    """teconnex.com -> teconnex, www.tatamotors.co.in -> tatamotors."""
    raw = (website or "").strip()
    if not raw:
        return ""
    host = urlparse(raw if "//" in raw else f"//{raw}").hostname or ""
    labels = [x for x in host.lower().split(".") if x and x != "www"]
    if len(labels) < 2:
        return labels[0] if labels else ""
    if len(labels) >= 3 and labels[-2] in SECOND_LEVEL and len(labels[-1]) == 2:
        return labels[-3]
    return labels[-2]


def email_matches_company(email, core):
    if not core or len(core) < 3:
        return False
    return core in email.partition("@")[2]


def split_emails(cell):
    seen = []
    for match in EMAIL_RE.findall(str(cell or "")):
        e = match.strip().lower().strip(".")
        if e not in seen:
            seen.append(e)
    return seen


def pick_column(headers, candidates):
    for cand in candidates:
        if cand in headers:
            return headers.index(cand)
    return None


def read_rows(file_path, sheet=None):
    if file_path.suffix.lower() == ".csv":
        with open(file_path, newline="", encoding="utf-8-sig") as f:
            return [tuple(r) for r in csv.reader(f)]
    import openpyxl
    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def import_file(file_path, db_path, sheet=None):
    rows = read_rows(file_path, sheet)
    if not rows:
        raise ValueError(f"No rows in {file_path}")
    headers = [str(h or "").strip().lower() for h in rows[0]]
    i_company = pick_column(headers, COMPANY_HEADERS)
    i_web = pick_column(headers, WEBSITE_HEADERS)
    i_email = pick_column(headers, EMAIL_HEADERS)
    i_note = pick_column(headers, NOTE_HEADERS)
    if i_company is None:
        raise ValueError(f"No company column found. Headers: {headers}")

    def cell(row, idx):
        if idx is None or idx >= len(row) or row[idx] is None:
            return ""
        return str(row[idx]).strip()

    conn = init_db(db_path)
    stats = {"rows": 0, "skipped_no_company": 0, "companies_new": 0,
             "companies_updated": 0, "emails_new": 0, "emails_other_domain": 0}
    try:
        for row in rows[1:]:
            stats["rows"] += 1
            name = cell(row, i_company)
            if not name:
                stats["skipped_no_company"] += 1
                continue
            key = name_key(name)
            website = cell(row, i_web)
            note = cell(row, i_note)
            existing = conn.execute(
                "SELECT id, website FROM companies WHERE name_key = ?", (key,)
            ).fetchone()
            if existing:
                company_id, old_web = existing
                if website and not old_web:
                    conn.execute(
                        "UPDATE companies SET website = ?, domain_core = ?, "
                        "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (website, domain_core(website), company_id),
                    )
                    stats["companies_updated"] += 1
                website = website or old_web
            else:
                cur = conn.execute(
                    "INSERT INTO companies (name, name_key, website, domain_core, "
                    "source_file, source_note) VALUES (?, ?, ?, ?, ?, ?)",
                    (name, key, website, domain_core(website), str(file_path), note),
                )
                company_id = cur.lastrowid
                stats["companies_new"] += 1

            core = domain_core(website)
            for email in split_emails(cell(row, i_email)):
                matches = email_matches_company(email, core)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO emails (company_id, email, matches_domain, source_file) "
                    "VALUES (?, ?, ?, ?)",
                    (company_id, email, 1 if matches else 0, str(file_path)),
                )
                if cur.rowcount:
                    stats["emails_new"] += 1
                    if not matches:
                        stats["emails_other_domain"] += 1
        conn.commit()
        stats["companies_total"] = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        stats["companies_with_email"] = conn.execute(
            "SELECT COUNT(DISTINCT company_id) FROM emails"
        ).fetchone()[0]
        stats["emails_total"] = conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
        stats["emails_matching_domain"] = conn.execute(
            "SELECT COUNT(*) FROM emails WHERE matches_domain = 1"
        ).fetchone()[0]
    finally:
        conn.close()
    return stats


def main():
    parser = argparse.ArgumentParser(description="Import India-present companies into the GCC leadership DB")
    parser.add_argument("--file", default=str(DEFAULT_FILE), help="xlsx or csv to import")
    parser.add_argument("--sheet", default=None, help="Sheet name (default: first sheet)")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    args = parser.parse_args()

    file_path = Path(args.file).expanduser()
    if not file_path.exists():
        raise FileNotFoundError(f"Import file not found: {file_path}")
    stats = import_file(file_path, Path(args.db), sheet=args.sheet)
    print(f"[Import] {file_path}")
    print(f"[DB]     {args.db}")
    for k, v in stats.items():
        print(f"  {k:24}: {v}")


if __name__ == "__main__":
    main()
