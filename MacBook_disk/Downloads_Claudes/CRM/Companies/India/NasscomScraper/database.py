"""SQLite helpers for Nasscom companies + website email scrape."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

import project_paths  # noqa: F401 — puts project root on sys.path
from project_paths import ensure_dirs, resolve_db_path

DB_PATH = resolve_db_path()

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    link TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scrape_queue (
    company_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | done | failed | skipped
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    pages_visited INTEGER NOT NULL DEFAULT 0,
    emails_found INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS company_emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    email TEXT NOT NULL,
    name TEXT,
    source_url TEXT NOT NULL,
    page_kind TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (company_id, email),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS visited_pages (
    company_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    status_code INTEGER,
    page_kind TEXT,
    emails_on_page INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (company_id, url),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE INDEX IF NOT EXISTS idx_company_emails_email ON company_emails(email);
CREATE INDEX IF NOT EXISTS idx_queue_status ON scrape_queue(status);

CREATE TABLE IF NOT EXISTS campaign_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    email TEXT NOT NULL,
    campaign_name TEXT,
    status TEXT NOT NULL,
    sent_at TEXT,
    error_message TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);
CREATE INDEX IF NOT EXISTS idx_campaign_deliveries_email ON campaign_deliveries(email);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    ensure_dirs()
    path = resolve_db_path(db_path)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(db_path: Path | str | None = None) -> sqlite3.Connection:
    conn = get_connection(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def save_companies(companies_list: list[dict[str, str]]) -> int:
    """Insert company name/link rows; ignore duplicates on name."""
    if not companies_list:
        return 0

    conn = init_db()
    cursor = conn.cursor()
    inserted_count = 0
    for company in companies_list:
        try:
            cursor.execute(
                """
                INSERT INTO companies (name, link)
                VALUES (?, ?)
                """,
                (company["name"].strip(), company["link"].strip()),
            )
            inserted_count += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    conn.close()
    return inserted_count


def ensure_queue(conn: sqlite3.Connection) -> int:
    """Enqueue companies that have a website link and are not yet in scrape_queue."""
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO scrape_queue (company_id, status)
        SELECT id, 'pending' FROM companies
        WHERE link IS NOT NULL AND TRIM(link) != ''
        """
    )
    conn.commit()
    return cur.rowcount


def peek_next_companies(
    conn: sqlite3.Connection,
    *,
    limit: int = 1,
    offset: int = 0,
) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT c.id, c.name, c.link
            FROM scrape_queue q
            JOIN companies c ON c.id = q.company_id
            WHERE q.status = 'pending'
              AND c.link IS NOT NULL AND TRIM(c.link) != ''
            ORDER BY c.id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    )


def claim_next_companies(conn: sqlite3.Connection, *, limit: int = 1) -> list[sqlite3.Row]:
    rows = peek_next_companies(conn, limit=limit, offset=0)
    for row in rows:
        conn.execute(
            """
            UPDATE scrape_queue
            SET status = 'running',
                attempts = attempts + 1,
                started_at = datetime('now'),
                updated_at = datetime('now'),
                last_error = NULL
            WHERE company_id = ?
            """,
            (row["id"],),
        )
    conn.commit()
    return rows


def mark_done(
    conn: sqlite3.Connection,
    company_id: int,
    *,
    pages_visited: int,
    emails_found: int,
) -> None:
    conn.execute(
        """
        UPDATE scrape_queue
        SET status = 'done',
            pages_visited = ?,
            emails_found = ?,
            finished_at = datetime('now'),
            updated_at = datetime('now')
        WHERE company_id = ?
        """,
        (pages_visited, emails_found, company_id),
    )
    conn.commit()


def mark_failed(conn: sqlite3.Connection, company_id: int, error: str) -> None:
    conn.execute(
        """
        UPDATE scrape_queue
        SET status = 'failed',
            last_error = ?,
            finished_at = datetime('now'),
            updated_at = datetime('now')
        WHERE company_id = ?
        """,
        (error[:1000], company_id),
    )
    conn.commit()


def mark_skipped(conn: sqlite3.Connection, company_id: int, reason: str) -> None:
    conn.execute(
        """
        UPDATE scrape_queue
        SET status = 'skipped',
            last_error = ?,
            finished_at = datetime('now'),
            updated_at = datetime('now')
        WHERE company_id = ?
        """,
        (reason[:1000], company_id),
    )
    conn.commit()


def save_emails(
    conn: sqlite3.Connection,
    company_id: int,
    emails: Iterable[dict[str, Any]],
) -> int:
    inserted = 0
    for item in emails:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO company_emails (
                company_id, email, name, source_url, page_kind
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                company_id,
                item["email"].lower().strip(),
                item.get("name"),
                item["source_url"],
                item.get("page_kind"),
            ),
        )
        inserted += cur.rowcount
    conn.commit()
    return inserted


def save_visited_page(
    conn: sqlite3.Connection,
    company_id: int,
    url: str,
    *,
    status_code: Optional[int],
    page_kind: str,
    emails_on_page: int,
) -> None:
    conn.execute(
        """
        INSERT INTO visited_pages (company_id, url, status_code, page_kind, emails_on_page)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(company_id, url) DO UPDATE SET
            status_code = excluded.status_code,
            page_kind = excluded.page_kind,
            emails_on_page = excluded.emails_on_page,
            fetched_at = datetime('now')
        """,
        (company_id, url, status_code, page_kind, emails_on_page),
    )
    conn.commit()


def stats(conn: sqlite3.Connection) -> dict[str, int]:
    out: dict[str, int] = {}
    out["companies"] = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    out["emails"] = conn.execute("SELECT COUNT(*) FROM company_emails").fetchone()[0]
    for status, n in conn.execute(
        "SELECT status, COUNT(*) FROM scrape_queue GROUP BY status"
    ):
        out[f"queue_{status}"] = n
    return out


def reset_failed(conn: sqlite3.Connection) -> int:
    cur = conn.execute(
        """
        UPDATE scrape_queue
        SET status = 'pending', last_error = NULL, updated_at = datetime('now')
        WHERE status IN ('failed', 'running')
        """
    )
    conn.commit()
    return cur.rowcount

def get_unsent_emails(conn: sqlite3.Connection, campaign_name: str, limit: int = 50) -> list[sqlite3.Row]:
    """Get emails that haven't been sent for the given campaign."""
    return list(
        conn.execute(
            """
            SELECT ce.id, ce.company_id, ce.email, c.name as company_name
            FROM company_emails ce
            JOIN companies c ON c.id = ce.company_id
            WHERE ce.email NOT IN (
                SELECT email FROM campaign_deliveries 
                WHERE campaign_name = ? AND status IN ('sent', 'failed_fatal')
            )
            GROUP BY ce.email
            ORDER BY ce.id
            LIMIT ?
            """,
            (campaign_name, limit),
        ).fetchall()
    )

def log_email_delivery(
    conn: sqlite3.Connection,
    company_id: int,
    email: str,
    campaign_name: str,
    status: str,
    error_msg: Optional[str] = None
) -> None:
    sent_at = None
    if status == 'sent':
        import time
        sent_at = time.strftime("%Y-%m-%d %H:%M:%S")
        
    conn.execute(
        """
        INSERT INTO campaign_deliveries (company_id, email, campaign_name, status, sent_at, error_message)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (company_id, email, campaign_name, status, sent_at, error_msg)
    )
    conn.commit()
