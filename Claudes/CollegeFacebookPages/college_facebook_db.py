"""SQLite tables + helpers for India college Facebook pages.

Own database (data/college_facebook_pages.db). The college list is copied from the
AISHE colleges DB (opened read-only) into the local colleges table.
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
    has_faculty_email INTEGER NOT NULL DEFAULT 0,
    imported_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS facebook_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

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

CREATE INDEX IF NOT EXISTS idx_facebook_queue_status ON facebook_search_queue(status);
CREATE INDEX IF NOT EXISTS idx_college_facebook_page ON college_facebook(facebook_page);
"""


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60)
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
        SELECT c.aishe_code, c.name, c.state, c.district,
               EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code)
        FROM colleges c WHERE c.name IS NOT NULL AND TRIM(c.name) != ''
        """
    ).fetchall()
    src.close()
    before = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO colleges (aishe_code, name, state, district, has_faculty_email) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute("INSERT OR IGNORE INTO facebook_search_queue (aishe_code) SELECT aishe_code FROM colleges")
    conn.execute("UPDATE facebook_search_queue SET status = 'pending' WHERE status = 'running'")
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
        f"SELECT COUNT(*) FROM facebook_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code "
        f"WHERE q.status = 'pending' {extra}",
        params,
    ).fetchone()[0]


def claim_colleges(conn: sqlite3.Connection, limit: int, states=None, districts=None) -> list[sqlite3.Row]:
    """Next pending colleges (marked running). Colleges with faculty emails come first."""
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district
        FROM facebook_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY c.has_faculty_email DESC, c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE facebook_search_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(conn: sqlite3.Connection, aishe_code: str, status: str, results: int = 0) -> None:
    conn.execute(
        "UPDATE facebook_search_queue SET status = ?, results = ?, last_error = NULL, "
        "searched_at = datetime('now') WHERE aishe_code = ?",
        (status, results, aishe_code),
    )
    conn.commit()


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        "UPDATE facebook_search_queue SET status = 'pending', last_error = ? WHERE aishe_code = ?",
        (error[:300], aishe_code),
    )
    conn.commit()


def requeue_empty(conn: sqlite3.Connection) -> int:
    """Colleges whose search came back with 0 results go back to pending."""
    cur = conn.execute("UPDATE facebook_search_queue SET status = 'pending' WHERE status = 'none' AND results = 0")
    conn.commit()
    return cur.rowcount


def save_pages(conn: sqlite3.Connection, aishe_code: str, college_name: str,
               pages: Iterable[dict[str, Any]]) -> int:
    """pages: [{handle, url, score, query, title}]. Best score becomes the primary page."""
    n = 0
    for h in pages:
        n += conn.execute(
            """
            INSERT OR IGNORE INTO college_facebook
                (aishe_code, college_name, facebook_page, facebook_url, match_score, search_query, result_title)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (aishe_code, college_name, h["handle"], h["url"], h.get("score"), h.get("query"), h.get("title")),
        ).rowcount
    conn.execute("UPDATE college_facebook SET is_primary = 0 WHERE aishe_code = ?", (aishe_code,))
    conn.execute(
        """
        UPDATE college_facebook SET is_primary = 1
        WHERE rowid = (SELECT rowid FROM college_facebook WHERE aishe_code = ?
                       ORDER BY match_score DESC, found_at ASC LIMIT 1)
        """,
        (aishe_code,),
    )
    return n


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{s}": n for s, n in conn.execute("SELECT status, COUNT(*) FROM facebook_search_queue GROUP BY 1")
    }
    out["colleges_with_page"] = conn.execute("SELECT COUNT(DISTINCT aishe_code) FROM college_facebook").fetchone()[0]
    out["pages_total"] = conn.execute("SELECT COUNT(*) FROM college_facebook").fetchone()[0]
    return out
