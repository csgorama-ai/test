"""SQLite tables + helpers for college Facebook pages.

Lives in the same database as faculty_db.py (colleges table in faculty_emails.db).
New tables only; the colleges table is not altered.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

FACEBOOK_SCHEMA = """
CREATE TABLE IF NOT EXISTS college_facebook (
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,          -- exactly colleges.name
    facebook_page TEXT NOT NULL,
    facebook_url TEXT NOT NULL,
    match_score REAL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    search_query TEXT,
    result_title TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (aishe_code, facebook_page),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS facebook_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_college_facebook_page ON college_facebook(facebook_page);
CREATE INDEX IF NOT EXISTS idx_facebook_queue_status ON facebook_search_queue(status);
"""


def init_facebook_schema(conn: sqlite3.Connection) -> int:
    """Create tables, queue every college once, requeue rows left 'running'. Returns newly queued."""
    conn.executescript(FACEBOOK_SCHEMA)
    before = conn.execute("SELECT COUNT(*) FROM facebook_search_queue").fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO facebook_search_queue (aishe_code) SELECT aishe_code FROM colleges"
    )
    conn.execute("UPDATE facebook_search_queue SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM facebook_search_queue").fetchone()[0] - before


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
        SELECT COUNT(*) FROM facebook_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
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
        SELECT c.aishe_code, c.name, c.state, c.district,
               EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code) AS has_emails
        FROM facebook_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY has_emails DESC, c.aishe_code ASC
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if not rows:
        return []
    codes = [r["aishe_code"] for r in rows]
    placeholders = ",".join("?" * len(codes))
    conn.execute(
        f"UPDATE facebook_search_queue SET status = 'running' WHERE aishe_code IN ({placeholders})",
        codes,
    )
    conn.commit()
    return rows


def finish_college(
    conn: sqlite3.Connection,
    aishe_code: str,
    status: str,
    results: int,
    last_error: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE facebook_search_queue
        SET status = ?, results = ?, last_error = ?, searched_at = datetime('now')
        WHERE aishe_code = ?
        """,
        (status, results, last_error, aishe_code),
    )
    conn.commit()


def requeue_empty(conn: sqlite3.Connection) -> int:
    """Colleges marked 'none' -> 'pending' to retry with an alternate query."""
    cur = conn.execute("UPDATE facebook_search_queue SET status = 'pending' WHERE status = 'none'")
    conn.commit()
    return cur.rowcount


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        """
        UPDATE facebook_search_queue
        SET status = 'pending', last_error = ?, searched_at = datetime('now')
        WHERE aishe_code = ?
        """,
        (error[:500], aishe_code),
    )
    conn.commit()


def save_pages(
    conn: sqlite3.Connection,
    aishe_code: str,
    college_name: str,
    pages: Iterable[dict[str, Any]],
) -> None:
    """Save only the single best match candidate page for a college."""
    pages_list = sorted(list(pages), key=lambda p: p.get("score", 0), reverse=True)
    if not pages_list:
        return
    best = pages_list[0]
    row = (
        aishe_code,
        college_name,
        best["handle"],
        best["url"],
        best.get("score"),
        1,  # is_primary = 1
        best.get("query"),
        best.get("title"),
    )
    with conn:
        conn.execute("DELETE FROM college_facebook WHERE aishe_code = ?", (aishe_code,))
        conn.execute(
            """
            INSERT OR REPLACE INTO college_facebook
                (aishe_code, college_name, facebook_page, facebook_url, match_score, is_primary, search_query, result_title)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )


def facebook_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for status, count in conn.execute(
        "SELECT status, COUNT(*) FROM facebook_search_queue GROUP BY status"
    ).fetchall():
        out[f"queue_{status}"] = count
    out["colleges_with_page"] = conn.execute(
        "SELECT COUNT(DISTINCT aishe_code) FROM college_facebook"
    ).fetchone()[0]
    out["pages_total"] = conn.execute("SELECT COUNT(*) FROM college_facebook").fetchone()[0]
    return out
