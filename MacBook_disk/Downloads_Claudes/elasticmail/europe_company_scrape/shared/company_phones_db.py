"""Phone tables + queue helpers for employer company DBs (companies_*.db)."""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

PHONE_SCHEMA = """
CREATE TABLE IF NOT EXISTS phone_scrape_queue (
    company_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none | failed | no_website
    phones INTEGER NOT NULL DEFAULT 0,
    pages INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    scraped_at TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS company_phones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    phone_display TEXT,
    phone_type TEXT NOT NULL,
    is_whatsapp INTEGER NOT NULL DEFAULT 0,
    source TEXT,
    source_url TEXT,
    context TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (company_id, phone),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE INDEX IF NOT EXISTS idx_company_phone_queue_status ON phone_scrape_queue(status);
CREATE INDEX IF NOT EXISTS idx_company_phones_type ON company_phones(phone_type);
CREATE INDEX IF NOT EXISTS idx_company_phones_company ON company_phones(company_id);
"""


def init_phone_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(PHONE_SCHEMA)
    conn.commit()


def seed_queue(conn: sqlite3.Connection) -> int:
    """Queue companies that have a website. Returns newly inserted queue rows."""
    before = conn.execute("SELECT COUNT(*) FROM phone_scrape_queue").fetchone()[0]
    conn.execute(
        """
        INSERT OR IGNORE INTO phone_scrape_queue (company_id)
        SELECT id FROM companies
        WHERE website IS NOT NULL AND TRIM(website) != ''
        """
    )
    conn.execute(
        "UPDATE phone_scrape_queue SET status = 'pending' WHERE status = 'running'"
    )
    conn.commit()
    after = conn.execute("SELECT COUNT(*) FROM phone_scrape_queue").fetchone()[0]
    return after - before


def ensure_queue_row(conn: sqlite3.Connection, company_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO phone_scrape_queue (company_id) VALUES (?)",
        (company_id,),
    )


def count_pending(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM phone_scrape_queue WHERE status = 'pending'"
    ).fetchone()[0]


def claim_companies(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    # Prefer companies that already have emails (more useful for outreach).
    rows = conn.execute(
        """
        SELECT c.id AS company_id, c.name, c.website, c.domain, c.city
        FROM phone_scrape_queue q
        JOIN companies c ON c.id = q.company_id
        WHERE q.status = 'pending'
        ORDER BY EXISTS (
            SELECT 1 FROM emails e WHERE e.company_id = c.id
        ) DESC, c.id
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE phone_scrape_queue SET status = 'running' WHERE company_id = ?",
            [(r["company_id"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_company(
    conn: sqlite3.Connection,
    company_id: int,
    status: str,
    phones: int = 0,
    pages: int = 0,
    error: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE phone_scrape_queue
        SET status = ?, phones = ?, pages = ?, last_error = ?,
            scraped_at = datetime('now')
        WHERE company_id = ?
        """,
        (status, phones, pages, (error or "")[:300] or None, company_id),
    )
    conn.commit()


def requeue_status(conn: sqlite3.Connection, statuses: list[str]) -> int:
    cur = conn.execute(
        f"UPDATE phone_scrape_queue SET status = 'pending' "
        f"WHERE status IN ({','.join('?' * len(statuses))})",
        statuses,
    )
    conn.commit()
    return cur.rowcount


def save_phones(
    conn: sqlite3.Connection,
    company_id: int,
    company_name: str,
    phones: Iterable[dict[str, Any]],
) -> int:
    n = 0
    for p in phones:
        n += conn.execute(
            """
            INSERT OR IGNORE INTO company_phones
                (company_id, company_name, phone, phone_display, phone_type,
                 is_whatsapp, source, source_url, context)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                company_id,
                company_name,
                p["phone"],
                p.get("display"),
                p["type"],
                int(p.get("whatsapp") or 0),
                p.get("source"),
                p.get("source_url"),
                (p.get("context") or "")[:200],
            ),
        ).rowcount
    return n


def phone_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{s}": n
        for s, n in conn.execute(
            "SELECT status, COUNT(*) FROM phone_scrape_queue GROUP BY 1"
        )
    }
    out["companies_with_phone"] = conn.execute(
        "SELECT COUNT(DISTINCT company_id) FROM company_phones"
    ).fetchone()[0]
    out["phones_total"] = conn.execute(
        "SELECT COUNT(*) FROM company_phones"
    ).fetchone()[0]
    for kind, n in conn.execute(
        "SELECT phone_type, COUNT(*) FROM company_phones GROUP BY 1 ORDER BY 2 DESC"
    ):
        out[f"phones_{kind}"] = n
    out["phones_whatsapp"] = conn.execute(
        "SELECT COUNT(*) FROM company_phones WHERE is_whatsapp = 1"
    ).fetchone()[0]
    return out
