"""SQLite schema and helpers for faculty email scraping."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from project_paths import resolve_db_path

DEFAULT_DB = resolve_db_path()

SCHEMA = """
CREATE TABLE IF NOT EXISTS colleges (
    aishe_code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    state TEXT,
    district TEXT,
    web_url TEXT,
    college_type TEXT,
    university_name TEXT,
    imported_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scrape_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | done | failed | skipped
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    pages_visited INTEGER NOT NULL DEFAULT 0,
    emails_found INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS faculty_emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aishe_code TEXT NOT NULL,
    email TEXT NOT NULL,
    name TEXT,
    designation TEXT,
    department TEXT,
    source_url TEXT NOT NULL,
    page_kind TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (aishe_code, email),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS visited_pages (
    aishe_code TEXT NOT NULL,
    url TEXT NOT NULL,
    status_code INTEGER,
    page_kind TEXT,
    emails_on_page INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (aishe_code, url),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS scrape_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_faculty_emails_email ON faculty_emails(email);
CREATE INDEX IF NOT EXISTS idx_faculty_emails_state ON colleges(state);
CREATE INDEX IF NOT EXISTS idx_queue_status ON scrape_queue(status);
"""


import time

def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 60000")
    conn.executescript(SCHEMA)
    return conn


def upsert_colleges(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]) -> int:
    sql = """
    INSERT INTO colleges (
        aishe_code, name, state, district, web_url, college_type, university_name
    ) VALUES (
        :aishe_code, :name, :state, :district, :web_url, :college_type, :university_name
    )
    ON CONFLICT(aishe_code) DO UPDATE SET
        name = excluded.name,
        state = excluded.state,
        district = excluded.district,
        web_url = excluded.web_url,
        college_type = excluded.college_type,
        university_name = excluded.university_name
    """
    count = 0
    for row in rows:
        if not row.get("aishe_code") or not row.get("name"):
            continue
        conn.execute(sql, row)
        conn.execute(
            """
            INSERT OR IGNORE INTO scrape_queue (aishe_code, status)
            VALUES (:aishe_code, 'pending')
            """,
            {"aishe_code": row["aishe_code"]},
        )
        count += 1
    conn.commit()
    return count


def claim_next_college(
    conn: sqlite3.Connection,
    *,
    state: Optional[str] = None,
    limit: int = 1,
) -> list[sqlite3.Row]:
    """Atomically claim pending colleges for scraping."""
    rows = peek_next_colleges(conn, state=state, limit=limit, offset=0)
    for row in rows:
        conn.execute(
            """
            UPDATE scrape_queue
            SET status = 'running',
                attempts = attempts + 1,
                started_at = datetime('now'),
                updated_at = datetime('now'),
                last_error = NULL
            WHERE aishe_code = ?
            """,
            (row["aishe_code"],),
        )
    conn.commit()
    return rows


def peek_next_colleges(
    conn: sqlite3.Connection,
    *,
    state: Optional[str] = None,
    limit: int = 1,
    offset: int = 0,
) -> list[sqlite3.Row]:
    """Read pending colleges without changing queue status (for dry-run)."""
    where = ["q.status = 'pending'", "c.web_url IS NOT NULL", "TRIM(c.web_url) != ''"]
    params: list[Any] = []
    if state:
        where.append("c.state = ?")
        params.append(state)

    sql = f"""
    SELECT c.aishe_code, c.name, c.state, c.district, c.web_url,
           c.college_type, c.university_name
    FROM scrape_queue q
    JOIN colleges c ON c.aishe_code = q.aishe_code
    WHERE {' AND '.join(where)}
    ORDER BY c.aishe_code
    LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])
    return list(conn.execute(sql, params).fetchall())


def mark_done(
    conn: sqlite3.Connection,
    aishe_code: str,
    *,
    pages_visited: int,
    emails_found: int,
) -> None:
    for attempt in range(5):
        try:
            conn.execute(
                """
                UPDATE scrape_queue
                SET status = 'done',
                    pages_visited = ?,
                    emails_found = ?,
                    finished_at = datetime('now'),
                    updated_at = datetime('now')
                WHERE aishe_code = ?
                """,
                (pages_visited, emails_found, aishe_code),
            )
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


def mark_failed(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    for attempt in range(5):
        try:
            conn.execute(
                """
                UPDATE scrape_queue
                SET status = 'failed',
                    last_error = ?,
                    finished_at = datetime('now'),
                    updated_at = datetime('now')
                WHERE aishe_code = ?
                """,
                (error[:1000], aishe_code),
            )
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


def mark_skipped(conn: sqlite3.Connection, aishe_code: str, reason: str) -> None:
    for attempt in range(5):
        try:
            conn.execute(
                """
                UPDATE scrape_queue
                SET status = 'skipped',
                    last_error = ?,
                    finished_at = datetime('now'),
                    updated_at = datetime('now')
                WHERE aishe_code = ?
                """,
                (reason[:1000], aishe_code),
            )
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


def save_emails(
    conn: sqlite3.Connection,
    aishe_code: str,
    emails: Iterable[dict[str, Any]],
) -> int:
    for attempt in range(5):
        try:
            inserted = 0
            for item in emails:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO faculty_emails (
                        aishe_code, email, name, designation, department, source_url, page_kind
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        aishe_code,
                        item["email"].lower().strip(),
                        item.get("name"),
                        item.get("designation"),
                        item.get("department"),
                        item["source_url"],
                        item.get("page_kind"),
                    ),
                )
                inserted += cur.rowcount
            conn.commit()
            return inserted
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


def save_visited_page(
    conn: sqlite3.Connection,
    aishe_code: str,
    url: str,
    *,
    status_code: Optional[int],
    page_kind: str,
    emails_on_page: int,
) -> None:
    for attempt in range(5):
        try:
            conn.execute(
                """
                INSERT INTO visited_pages (aishe_code, url, status_code, page_kind, emails_on_page)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(aishe_code, url) DO UPDATE SET
                    status_code = excluded.status_code,
                    page_kind = excluded.page_kind,
                    emails_on_page = excluded.emails_on_page,
                    fetched_at = datetime('now')
                """,
                (aishe_code, url, status_code, page_kind, emails_on_page),
            )
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


def stats(conn: sqlite3.Connection) -> dict[str, int]:
    out: dict[str, int] = {}
    out["colleges"] = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]
    out["emails"] = conn.execute("SELECT COUNT(*) FROM faculty_emails").fetchone()[0]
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


def requeue_zero_email_colleges(conn: sqlite3.Connection) -> int:
    """Re-queue colleges marked done/failed that still have no faculty emails.

    Targets sites already crawled (or failed) but with zero saved emails, so a
    newer extractor (e.g. [at]/[dot] forms) can try again.
    """
    cur = conn.execute(
        """
        UPDATE scrape_queue
        SET status = 'pending',
            last_error = NULL,
            updated_at = datetime('now')
        WHERE status IN ('done', 'failed', 'skipped')
          AND COALESCE(emails_found, 0) = 0
          AND aishe_code IN (
            SELECT c.aishe_code
            FROM colleges c
            WHERE c.web_url IS NOT NULL
              AND TRIM(c.web_url) != ''
              AND NOT EXISTS (
                SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code
              )
          )
        """
    )
    conn.commit()
    return cur.rowcount
