"""SQLite tables + helpers for college Instagram handles (and phone numbers, later).

Lives in the same database as faculty_db.py (colleges table). New tables only;
the colleges table is not altered.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

INSTAGRAM_SCHEMA = """
CREATE TABLE IF NOT EXISTS college_instagram (
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,          -- exactly colleges.name
    instagram_handle TEXT NOT NULL,
    instagram_url TEXT NOT NULL,
    match_score REAL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    search_query TEXT,
    result_title TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (aishe_code, instagram_handle),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS instagram_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

-- Phone numbers (filled later): one row per college + number
CREATE TABLE IF NOT EXISTS college_phones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,          -- exactly colleges.name
    phone TEXT NOT NULL,
    phone_type TEXT,                     -- landline | mobile | whatsapp
    source_url TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (aishe_code, phone),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_college_instagram_handle ON college_instagram(instagram_handle);
CREATE INDEX IF NOT EXISTS idx_instagram_queue_status ON instagram_search_queue(status);
"""


def init_instagram_schema(conn: sqlite3.Connection) -> int:
    """Create tables, queue every college once, requeue rows left 'running'. Returns newly queued."""
    conn.executescript(INSTAGRAM_SCHEMA)
    before = conn.execute("SELECT COUNT(*) FROM instagram_search_queue").fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO instagram_search_queue (aishe_code) SELECT aishe_code FROM colleges"
    )
    conn.execute("UPDATE instagram_search_queue SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM instagram_search_queue").fetchone()[0] - before


def _place_filter(states: Optional[list[str]], districts: Optional[list[str]]) -> tuple[str, list[str]]:
    extra, params = "", []
    if states:
        extra += f" AND LOWER(TRIM(c.state)) IN ({','.join('?' * len(states))})"
        params += [s.strip().lower() for s in states]
    if districts:
        extra += f" AND LOWER(TRIM(c.district)) IN ({','.join('?' * len(districts))})"
        params += [d.strip().lower() for d in districts]
    return extra, params


def count_pending(
    conn: sqlite3.Connection,
    states: Optional[list[str]] = None,
    districts: Optional[list[str]] = None,
) -> int:
    extra, params = _place_filter(states, districts)
    return conn.execute(
        f"""
        SELECT COUNT(*) FROM instagram_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        """,
        params,
    ).fetchone()[0]


def claim_colleges(
    conn: sqlite3.Connection,
    limit: int,
    states: Optional[list[str]] = None,
    districts: Optional[list[str]] = None,
) -> list[sqlite3.Row]:
    """Next pending colleges (marked running). Colleges with faculty emails come first."""
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district
        FROM instagram_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code) DESC,
                 c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE instagram_search_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(
    conn: sqlite3.Connection,
    aishe_code: str,
    status: str,
    results: int = 0,
    error: Optional[str] = None,
) -> None:
    conn.execute(
        "UPDATE instagram_search_queue SET status = ?, results = ?, last_error = ?, "
        "searched_at = datetime('now') WHERE aishe_code = ?",
        (status, results, error, aishe_code),
    )


def requeue_empty(conn: sqlite3.Connection) -> int:
    """Colleges whose search came back with 0 results go back to pending."""
    cur = conn.execute(
        "UPDATE instagram_search_queue SET status = 'pending' WHERE status = 'none' AND results = 0"
    )
    conn.commit()
    return cur.rowcount


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        "UPDATE instagram_search_queue SET status = 'pending', last_error = ? WHERE aishe_code = ?",
        (error, aishe_code),
    )


def save_handles(
    conn: sqlite3.Connection,
    aishe_code: str,
    college_name: str,
    handles: Iterable[dict[str, Any]],
) -> int:
    """handles: [{handle, score, query, title}]. Best score becomes the primary handle."""
    n = 0
    for h in handles:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO college_instagram
                (aishe_code, college_name, instagram_handle, instagram_url,
                 match_score, search_query, result_title)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aishe_code,
                college_name,
                h["handle"],
                f"https://www.instagram.com/{h['handle']}/",
                h.get("score"),
                h.get("query"),
                h.get("title"),
            ),
        )
        n += cur.rowcount
    conn.execute("UPDATE college_instagram SET is_primary = 0 WHERE aishe_code = ?", (aishe_code,))
    conn.execute(
        """
        UPDATE college_instagram SET is_primary = 1
        WHERE rowid = (SELECT rowid FROM college_instagram WHERE aishe_code = ?
                       ORDER BY match_score DESC, found_at ASC LIMIT 1)
        """,
        (aishe_code,),
    )
    return n


def instagram_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{status}": n
        for status, n in conn.execute("SELECT status, COUNT(*) FROM instagram_search_queue GROUP BY 1")
    }
    out["colleges_with_handle"] = conn.execute(
        "SELECT COUNT(DISTINCT aishe_code) FROM college_instagram"
    ).fetchone()[0]
    out["handles_total"] = conn.execute("SELECT COUNT(*) FROM college_instagram").fetchone()[0]
    return out
