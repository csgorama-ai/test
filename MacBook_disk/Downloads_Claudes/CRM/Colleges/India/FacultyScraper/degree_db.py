"""SQLite tables + helpers for degrees offered by colleges.

Lives in the same database as faculty_db.py (colleges table). New tables only;
the colleges table is not altered.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

DEGREE_SCHEMA = """
CREATE TABLE IF NOT EXISTS college_degrees (
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,
    degree TEXT NOT NULL,                -- canonical short form, e.g. B.A.
    degree_name TEXT NOT NULL,           -- Bachelor of Arts
    source_url TEXT,
    search_query TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (aishe_code, degree),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS degree_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    degrees_found INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_college_degrees_degree ON college_degrees(degree);
CREATE INDEX IF NOT EXISTS idx_degree_queue_status ON degree_search_queue(status);
"""


def init_degree_schema(conn: sqlite3.Connection) -> int:
    """Create tables and queue every college that has a website. Returns newly queued.

    Rows left 'running' by a stopped run go back to pending.
    """
    conn.executescript(DEGREE_SCHEMA)
    before = conn.execute("SELECT COUNT(*) FROM degree_search_queue").fetchone()[0]
    conn.execute(
        """
        INSERT OR IGNORE INTO degree_search_queue (aishe_code)
        SELECT aishe_code FROM colleges
        WHERE web_url IS NOT NULL AND TRIM(web_url) != ''
        """
    )
    conn.execute("UPDATE degree_search_queue SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM degree_search_queue").fetchone()[0] - before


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
        SELECT COUNT(*) FROM degree_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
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
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url
        FROM degree_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code) DESC,
                 c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE degree_search_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(
    conn: sqlite3.Connection,
    aishe_code: str,
    status: str,
    results: int = 0,
    degrees_found: int = 0,
    error: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE degree_search_queue
        SET status = ?, results = ?, degrees_found = ?, last_error = ?,
            searched_at = datetime('now')
        WHERE aishe_code = ?
        """,
        (status, results, degrees_found, error, aishe_code),
    )


def requeue_empty(conn: sqlite3.Connection) -> int:
    """Colleges whose search came back with 0 results go back to pending."""
    cur = conn.execute(
        "UPDATE degree_search_queue SET status = 'pending' WHERE status = 'none' AND results = 0"
    )
    conn.commit()
    return cur.rowcount


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        "UPDATE degree_search_queue SET status = 'pending', last_error = ? WHERE aishe_code = ?",
        (error, aishe_code),
    )


def save_degrees(
    conn: sqlite3.Connection,
    aishe_code: str,
    college_name: str,
    degrees: Iterable[dict[str, Any]],
) -> int:
    """degrees: [{degree, degree_name, source_url, query}]."""
    n = 0
    for item in degrees:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO college_degrees
                (aishe_code, college_name, degree, degree_name, source_url, search_query)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                aishe_code,
                college_name,
                item["degree"],
                item["degree_name"],
                item.get("source_url") or "",
                item.get("query") or "",
            ),
        )
        n += cur.rowcount
    return n


def degree_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{status}": n
        for status, n in conn.execute("SELECT status, COUNT(*) FROM degree_search_queue GROUP BY 1")
    }
    out["colleges_with_degree"] = conn.execute(
        "SELECT COUNT(DISTINCT aishe_code) FROM college_degrees"
    ).fetchone()[0]
    out["degrees_total"] = conn.execute("SELECT COUNT(*) FROM college_degrees").fetchone()[0]
    return out
