"""SQLite tables + helpers for India college phone numbers.

Own database (data/college_phones.db). The college list (with websites) is copied
from the AISHE colleges DB (opened read-only) into the local colleges table.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS colleges (
    aishe_code TEXT PRIMARY KEY,
    name TEXT NOT NULL,                  -- exactly as in the AISHE colleges DB
    state TEXT,
    district TEXT,
    web_url TEXT,
    has_faculty_email INTEGER NOT NULL DEFAULT 0,
    imported_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS phone_scrape_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none | failed | no_website
    phones INTEGER NOT NULL DEFAULT 0,
    pages INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    scraped_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

-- One row per college + number
CREATE TABLE IF NOT EXISTS college_phones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,          -- exactly colleges.name
    phone TEXT NOT NULL,                 -- +91XXXXXXXXXX (toll-free: 1800XXXXXXX)
    phone_display TEXT,                  -- as written on the page
    phone_type TEXT NOT NULL,            -- mobile | landline | toll_free
    is_whatsapp INTEGER NOT NULL DEFAULT 0,
    source TEXT,                         -- tel_link | whatsapp_link | text
    source_url TEXT,
    context TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (aishe_code, phone),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_phone_queue_status ON phone_scrape_queue(status);
CREATE INDEX IF NOT EXISTS idx_college_phones_type ON college_phones(phone_type);
"""


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.executescript(SCHEMA)
    return conn


def import_colleges(conn: sqlite3.Connection, source_db: Path) -> int:
    """Copy new colleges from the AISHE DB (read-only) and queue them. Returns new."""
    src = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True, timeout=60)
    rows = src.execute(
        """
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url,
               EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code)
        FROM colleges c WHERE c.name IS NOT NULL AND TRIM(c.name) != ''
        """
    ).fetchall()
    src.close()
    before = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO colleges (aishe_code, name, state, district, web_url, has_faculty_email) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute("INSERT OR IGNORE INTO phone_scrape_queue (aishe_code) SELECT aishe_code FROM colleges")
    conn.execute("UPDATE phone_scrape_queue SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0] - before


def _place_filter(states: Optional[list[str]], districts: Optional[list[str]]) -> tuple[str, list[str]]:
    extra, params = "", []
    if states:
        extra += f" AND LOWER(TRIM(c.state)) IN ({','.join('?' * len(states))})"
        params += [s.strip().lower() for s in states]
    if districts:
        extra += f" AND LOWER(TRIM(c.district)) IN ({','.join('?' * len(districts))})"
        params += [d.strip().lower() for d in districts]
    return extra, params


def count_pending(conn: sqlite3.Connection, states=None, districts=None) -> int:
    extra, params = _place_filter(states, districts)
    return conn.execute(
        f"SELECT COUNT(*) FROM phone_scrape_queue q JOIN colleges c ON c.aishe_code = q.aishe_code "
        f"WHERE q.status = 'pending' {extra}",
        params,
    ).fetchone()[0]


def claim_colleges(conn: sqlite3.Connection, limit: int, states=None, districts=None) -> list[sqlite3.Row]:
    """Next pending colleges (marked running). Colleges with faculty emails come first."""
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url
        FROM phone_scrape_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY c.has_faculty_email DESC, c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE phone_scrape_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(conn: sqlite3.Connection, aishe_code: str, status: str, phones: int = 0,
                   pages: int = 0, error: Optional[str] = None) -> None:
    conn.execute(
        "UPDATE phone_scrape_queue SET status = ?, phones = ?, pages = ?, last_error = ?, "
        "scraped_at = datetime('now') WHERE aishe_code = ?",
        (status, phones, pages, (error or "")[:300] or None, aishe_code),
    )
    conn.commit()


def requeue_status(conn: sqlite3.Connection, statuses: list[str]) -> int:
    """Put colleges with these statuses (e.g. failed, none) back to pending."""
    cur = conn.execute(
        f"UPDATE phone_scrape_queue SET status = 'pending' WHERE status IN ({','.join('?' * len(statuses))})",
        statuses,
    )
    conn.commit()
    return cur.rowcount


def save_phones(conn: sqlite3.Connection, aishe_code: str, college_name: str,
                phones: Iterable[dict[str, Any]]) -> int:
    """phones: [{phone, display, type, whatsapp, source, source_url, context}]. Returns new rows."""
    n = 0
    for p in phones:
        n += conn.execute(
            """
            INSERT OR IGNORE INTO college_phones
                (aishe_code, college_name, phone, phone_display, phone_type, is_whatsapp,
                 source, source_url, context)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (aishe_code, college_name, p["phone"], p.get("display"), p["type"], p.get("whatsapp", 0),
             p.get("source"), p.get("source_url"), (p.get("context") or "")[:200]),
        ).rowcount
    return n


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{s}": n for s, n in conn.execute("SELECT status, COUNT(*) FROM phone_scrape_queue GROUP BY 1")
    }
    out["colleges_with_phone"] = conn.execute("SELECT COUNT(DISTINCT aishe_code) FROM college_phones").fetchone()[0]
    out["phones_total"] = conn.execute("SELECT COUNT(*) FROM college_phones").fetchone()[0]
    for kind, n in conn.execute("SELECT phone_type, COUNT(*) FROM college_phones GROUP BY 1 ORDER BY 2 DESC"):
        out[f"phones_{kind}"] = n
    out["phones_whatsapp"] = conn.execute("SELECT COUNT(*) FROM college_phones WHERE is_whatsapp = 1").fetchone()[0]
    return out
