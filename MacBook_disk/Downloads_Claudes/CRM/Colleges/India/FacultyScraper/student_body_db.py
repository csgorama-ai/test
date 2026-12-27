"""SQLite tables + helpers for college student-body / cell emails.

Lives in the same database as faculty_db.py (colleges table). New tables only;
the colleges table is not altered.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

STUDENT_BODY_SCHEMA = """
CREATE TABLE IF NOT EXISTS student_body_emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,
    email TEXT NOT NULL,
    role_tag TEXT NOT NULL,
    -- student_council | students_union | sac | e_cell | placement_cell | other
    source_url TEXT,
    search_query TEXT,
    result_title TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (aishe_code, email, role_tag),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS student_body_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    emails_found INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_student_body_emails_aishe ON student_body_emails(aishe_code);
CREATE INDEX IF NOT EXISTS idx_student_body_emails_role ON student_body_emails(role_tag);
CREATE INDEX IF NOT EXISTS idx_student_body_queue_status ON student_body_search_queue(status);
"""


def init_student_body_schema(conn: sqlite3.Connection) -> int:
    """Create tables, queue every college once, requeue rows left 'running'. Returns newly queued."""
    conn.executescript(STUDENT_BODY_SCHEMA)
    before = conn.execute("SELECT COUNT(*) FROM student_body_search_queue").fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO student_body_search_queue (aishe_code) SELECT aishe_code FROM colleges"
    )
    conn.execute(
        "UPDATE student_body_search_queue SET status = 'pending' WHERE status = 'running'"
    )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM student_body_search_queue").fetchone()[0] - before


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
        SELECT COUNT(*) FROM student_body_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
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
    """Next pending colleges (marked running). Colleges with a website come first."""
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url
        FROM student_body_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY
            CASE WHEN c.web_url IS NOT NULL AND TRIM(c.web_url) != ''
                      AND LOWER(TRIM(c.web_url)) NOT IN ('na','n/a','nil','-','none','null')
                 THEN 0 ELSE 1 END,
            c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE student_body_search_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(
    conn: sqlite3.Connection,
    aishe_code: str,
    status: str,
    results: int = 0,
    emails_found: int = 0,
    error: Optional[str] = None,
) -> None:
    conn.execute(
        "UPDATE student_body_search_queue SET status = ?, results = ?, emails_found = ?, "
        "last_error = ?, searched_at = datetime('now') WHERE aishe_code = ?",
        (status, results, emails_found, error, aishe_code),
    )


def requeue_empty(conn: sqlite3.Connection) -> int:
    """Colleges whose search came back with 0 emails go back to pending."""
    cur = conn.execute(
        "UPDATE student_body_search_queue SET status = 'pending' "
        "WHERE status = 'none' AND emails_found = 0"
    )
    conn.commit()
    return cur.rowcount


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        "UPDATE student_body_search_queue SET status = 'pending', last_error = ? WHERE aishe_code = ?",
        (error, aishe_code),
    )


def save_emails(
    conn: sqlite3.Connection,
    aishe_code: str,
    college_name: str,
    rows: Iterable[dict[str, Any]],
) -> int:
    """rows: [{email, role_tag, source_url, search_query, result_title}]."""
    n = 0
    for row in rows:
        email = (row.get("email") or "").strip().lower()
        role = (row.get("role_tag") or "other").strip()
        if not email or "@" not in email:
            continue
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO student_body_emails
                (aishe_code, college_name, email, role_tag, source_url, search_query, result_title)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aishe_code,
                college_name,
                email,
                role,
                row.get("source_url"),
                row.get("search_query"),
                row.get("result_title"),
            ),
        )
        n += cur.rowcount
    return n


def student_body_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{status}": n
        for status, n in conn.execute(
            "SELECT status, COUNT(*) FROM student_body_search_queue GROUP BY 1"
        )
    }
    out["colleges_with_email"] = conn.execute(
        "SELECT COUNT(DISTINCT aishe_code) FROM student_body_emails"
    ).fetchone()[0]
    out["emails_total"] = conn.execute("SELECT COUNT(*) FROM student_body_emails").fetchone()[0]
    for role, n in conn.execute(
        "SELECT role_tag, COUNT(*) FROM student_body_emails GROUP BY 1 ORDER BY 2 DESC"
    ):
        out[f"role_{role}"] = n
    return out
