"""SQLite helpers for Europe company + email scrape."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def connect(db_path: Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=120.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS search_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL UNIQUE,
            city TEXT,
            industry TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            results_found INTEGER DEFAULT 0,
            companies_added INTEGER DEFAULT 0,
            emails_added INTEGER DEFAULT 0,
            last_error TEXT,
            started_at TEXT,
            finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_search_queries_status
            ON search_queries(status);

        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            website TEXT,
            domain TEXT,
            city TEXT,
            industry TEXT,
            source_query TEXT,
            created_at TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_companies_domain
            ON companies(domain) WHERE domain IS NOT NULL AND domain != '';

        CREATE TABLE IF NOT EXISTS emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            source_page TEXT,
            created_at TEXT,
            UNIQUE(company_id, email),
            FOREIGN KEY(company_id) REFERENCES companies(id)
        );
        CREATE INDEX IF NOT EXISTS idx_emails_company ON emails(company_id);

        CREATE TABLE IF NOT EXISTS scrape_meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );

        -- name-only list entries, looked up after all list queries (linked lists first).
        -- status: pending / running / found / known / not_found
        CREATE TABLE IF NOT EXISTS list_names (
            name_key TEXT PRIMARY KEY,
            name TEXT,
            source TEXT,
            city TEXT,
            industry TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            website TEXT,
            looked_up_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_list_names_status ON list_names(status);
        """
    )
    # kind: 'search' = crawl each result site; 'list' = result pages are lists /
    # directories, crawl the company sites they link to
    cols = {r[1] for r in conn.execute("PRAGMA table_info(search_queries)")}
    if "kind" not in cols:
        conn.execute("ALTER TABLE search_queries ADD COLUMN kind TEXT DEFAULT 'search'")
    conn.commit()


def domain_from_url(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def upsert_company(
    conn: sqlite3.Connection,
    *,
    name: str,
    website: str,
    city: str,
    industry: str,
    source_query: str,
) -> tuple[int, bool]:
    """Insert company by domain. Returns (company_id, inserted_new)."""
    domain = domain_from_url(website)
    if not domain:
        return 0, False
    row = conn.execute(
        "SELECT id FROM companies WHERE domain = ?", (domain,)
    ).fetchone()
    if row:
        return int(row["id"]), False
    cur = conn.execute(
        """
        INSERT INTO companies (name, website, domain, city, industry, source_query, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (name or domain, website, domain, city, industry, source_query, utc_now()),
    )
    return int(cur.lastrowid), True


def insert_emails(
    conn: sqlite3.Connection,
    company_id: int,
    emails: set[str],
    source_page: str,
) -> int:
    if company_id <= 0 or not emails:
        return 0
    added = 0
    for email in emails:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO emails (company_id, email, source_page, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (company_id, email.lower().strip(), source_page, utc_now()),
        )
        if cur.rowcount:
            added += 1
    return added


def seed_queries(
    conn: sqlite3.Connection,
    queries: list[tuple[str, str, str]],
) -> int:
    """queries: list of (query, city, industry[, kind]). Returns newly inserted count."""
    before = conn.execute("SELECT COUNT(*) FROM search_queries").fetchone()[0]
    for row in queries:
        query, city, industry = row[:3]
        kind = row[3] if len(row) > 3 else "search"
        conn.execute(
            """
            INSERT OR IGNORE INTO search_queries (query, city, industry, status, kind)
            VALUES (?, ?, ?, 'pending', ?)
            """,
            (query, city, industry, kind),
        )
    conn.commit()
    after = conn.execute("SELECT COUNT(*) FROM search_queries").fetchone()[0]
    return after - before


def claim_next_query(conn: sqlite3.Connection, kind: str | None = None) -> sqlite3.Row | None:
    """Atomically claim one pending query for a worker (only that kind when given)."""
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        f"""
        SELECT id, query, city, industry, kind FROM search_queries
        WHERE status = 'pending' {"AND kind = ?" if kind else ""}
        ORDER BY CASE WHEN kind = 'list' THEN 0 ELSE 1 END, id ASC
        LIMIT 1
        """,
        (kind,) if kind else (),
    ).fetchone()
    if not row:
        conn.commit()
        return None
    cur = conn.execute(
        """
        UPDATE search_queries
        SET status = 'running', started_at = ?, last_error = NULL
        WHERE id = ? AND status = 'pending'
        """,
        (utc_now(), row["id"]),
    )
    if cur.rowcount == 0:
        conn.commit()
        return None
    conn.commit()
    return row


def reclaim_stale_running(conn: sqlite3.Connection) -> int:
    """On restart, put interrupted 'running' queries back to pending."""
    cur = conn.execute(
        """
        UPDATE search_queries
        SET status = 'pending', started_at = NULL, last_error = NULL
        WHERE status = 'running'
        """
    )
    conn.commit()
    return int(cur.rowcount or 0)


def requeue_query(conn: sqlite3.Connection, query_id: int, reason: str) -> None:
    """Put a query back to pending (search blocked, not a real empty result)."""
    conn.execute(
        """
        UPDATE search_queries
        SET status = 'pending', started_at = NULL, last_error = ?
        WHERE id = ?
        """,
        (reason[:500], query_id),
    )
    conn.commit()


def company_exists(conn: sqlite3.Connection, website: str) -> bool:
    domain = domain_from_url(website)
    if not domain:
        return False
    row = conn.execute(
        "SELECT 1 FROM companies WHERE domain = ?", (domain,)
    ).fetchone()
    return row is not None


_NAME_SUFFIXES = {"inc", "llc", "ltd", "limited", "corp", "corporation", "co", "gmbh", "plc", "the"}


def name_key(name: str) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", (name or "").lower().replace("&", " and ")).split()
    return " ".join(w for w in words if w not in _NAME_SUFFIXES)


def known_company_name_keys(conn: sqlite3.Connection) -> set[str]:
    keys = {name_key(r[0]) for r in conn.execute(
        "SELECT name FROM companies WHERE name IS NOT NULL AND name != ''"
    )}
    keys.discard("")
    return keys


def queue_list_names(conn: sqlite3.Connection, names: list[str], source: str, city: str, industry: str) -> int:
    """Queue name-only list entries once per name across all lists; returns newly queued."""
    before = conn.total_changes
    for n in names:
        key = name_key(n)
        if key:
            conn.execute(
                "INSERT OR IGNORE INTO list_names (name_key, name, source, city, industry) "
                "VALUES (?, ?, ?, ?, ?)",
                (key, n.strip(), source, city, industry),
            )
    conn.commit()
    return conn.total_changes - before


def claim_next_list_name(conn: sqlite3.Connection) -> sqlite3.Row | None:
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT name_key, name, source, city, industry FROM list_names "
        "WHERE status = 'pending' ORDER BY rowid LIMIT 1"
    ).fetchone()
    if row:
        conn.execute("UPDATE list_names SET status = 'running' WHERE name_key = ?", (row["name_key"],))
    conn.commit()
    return row


def finish_list_name(conn: sqlite3.Connection, key: str, status: str, website: str | None = None) -> None:
    conn.execute(
        "UPDATE list_names SET status = ?, website = ?, looked_up_at = ? WHERE name_key = ?",
        (status, website, utc_now(), key),
    )
    conn.commit()


def reclaim_stale_list_names(conn: sqlite3.Connection) -> int:
    cur = conn.execute("UPDATE list_names SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return int(cur.rowcount or 0)


def list_name_counts(conn: sqlite3.Connection) -> dict:
    return {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM list_names GROUP BY status")}


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM scrape_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO scrape_meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def mark_query_done(
    conn: sqlite3.Connection,
    query_id: int,
    *,
    results_found: int,
    companies_added: int,
    emails_added: int,
    error: str | None = None,
) -> None:
    status = "failed" if error else "done"
    conn.execute(
        """
        UPDATE search_queries
        SET status = ?, results_found = ?, companies_added = ?, emails_added = ?,
            last_error = ?, finished_at = ?
        WHERE id = ?
        """,
        (
            status,
            results_found,
            companies_added,
            emails_added,
            error,
            utc_now(),
            query_id,
        ),
    )
    conn.commit()


def status_counts(conn: sqlite3.Connection) -> dict:
    out = {"companies": 0, "emails": 0, "queries": {}}
    out["companies"] = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    out["emails"] = conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
    for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM search_queries GROUP BY status"
    ):
        out["queries"][row["status"]] = row["n"]
    return out
