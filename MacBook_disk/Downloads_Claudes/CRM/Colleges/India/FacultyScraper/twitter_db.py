"""SQLite tables + helpers for college Twitter / X handles.

Own database (data/college_twitter.db). College list is copied read-only from
faculty_emails.db so this scrape never locks the main AISHE/address DB.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from project_paths import DATA_DIR, DEFAULT_DB

DEFAULT_TWITTER_DB = DATA_DIR / "college_twitter.db"
SOURCE_COLLEGES_DB = DEFAULT_DB

TWITTER_SCHEMA = """
CREATE TABLE IF NOT EXISTS colleges (
    aishe_code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    state TEXT,
    district TEXT,
    web_url TEXT,
    has_faculty_email INTEGER NOT NULL DEFAULT 0,
    imported_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS college_twitter (
    aishe_code TEXT NOT NULL,
    college_name TEXT NOT NULL,
    twitter_handle TEXT NOT NULL,
    twitter_url TEXT NOT NULL,
    match_score REAL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    search_query TEXT,
    result_title TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (aishe_code, twitter_handle),
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS twitter_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none
    results INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_college_twitter_handle ON college_twitter(twitter_handle);
CREATE INDEX IF NOT EXISTS idx_twitter_queue_status ON twitter_search_queue(status);
"""


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_TWITTER_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.executescript(TWITTER_SCHEMA)
    return conn


def import_colleges(conn: sqlite3.Connection, source_db: Path | str | None = None) -> int:
    """Copy colleges from AISHE faculty_emails.db (read-only). Returns newly inserted count."""
    src_path = Path(source_db or SOURCE_COLLEGES_DB)
    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True, timeout=60)
    try:
        rows = src.execute(
            """
            SELECT c.aishe_code, c.name, c.state, c.district, c.web_url,
                   EXISTS (SELECT 1 FROM faculty_emails f WHERE f.aishe_code = c.aishe_code)
            FROM colleges c
            WHERE c.name IS NOT NULL AND TRIM(c.name) != ''
            """
        ).fetchall()
    finally:
        src.close()

    before = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO colleges "
        "(aishe_code, name, state, district, web_url, has_faculty_email) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute(
        "INSERT OR IGNORE INTO twitter_search_queue (aishe_code) SELECT aishe_code FROM colleges"
    )
    conn.execute(
        "UPDATE twitter_search_queue SET status = 'pending' WHERE status = 'running'"
    )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0] - before


def init_twitter_schema(
    conn: sqlite3.Connection,
    source_db: Path | str | None = None,
) -> int:
    """Ensure schema + import/queue colleges. Returns newly queued college count."""
    conn.executescript(TWITTER_SCHEMA)
    before_q = conn.execute("SELECT COUNT(*) FROM twitter_search_queue").fetchone()[0]
    import_colleges(conn, source_db=source_db)
    after_q = conn.execute("SELECT COUNT(*) FROM twitter_search_queue").fetchone()[0]
    return max(0, after_q - before_q)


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
        SELECT COUNT(*) FROM twitter_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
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
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district
        FROM twitter_search_queue q JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY c.has_faculty_email DESC, c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE twitter_search_queue SET status = 'running' WHERE aishe_code = ?",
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
        "UPDATE twitter_search_queue SET status = ?, results = ?, last_error = ?, "
        "searched_at = datetime('now') WHERE aishe_code = ?",
        (status, results, error, aishe_code),
    )


def requeue_empty(conn: sqlite3.Connection) -> int:
    cur = conn.execute(
        "UPDATE twitter_search_queue SET status = 'pending' WHERE status = 'none' AND results = 0"
    )
    conn.commit()
    return cur.rowcount


def requeue_college(conn: sqlite3.Connection, aishe_code: str, error: str) -> None:
    conn.execute(
        "UPDATE twitter_search_queue SET status = 'pending', last_error = ? WHERE aishe_code = ?",
        (error, aishe_code),
    )


def save_handles(
    conn: sqlite3.Connection,
    aishe_code: str,
    college_name: str,
    handles: Iterable[dict[str, Any]],
) -> int:
    n = 0
    for h in handles:
        handle = (h["handle"] or "").strip().lstrip("@").lower()
        if not handle:
            continue
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO college_twitter
                (aishe_code, college_name, twitter_handle, twitter_url,
                 match_score, search_query, result_title)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aishe_code,
                college_name,
                handle,
                f"https://x.com/{handle}",
                h.get("score"),
                h.get("query"),
                h.get("title"),
            ),
        )
        n += cur.rowcount
    conn.execute("UPDATE college_twitter SET is_primary = 0 WHERE aishe_code = ?", (aishe_code,))
    conn.execute(
        """
        UPDATE college_twitter SET is_primary = 1
        WHERE rowid = (SELECT rowid FROM college_twitter WHERE aishe_code = ?
                       ORDER BY match_score DESC, found_at ASC LIMIT 1)
        """,
        (aishe_code,),
    )
    return n


def twitter_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queue_{status}": n
        for status, n in conn.execute("SELECT status, COUNT(*) FROM twitter_search_queue GROUP BY 1")
    }
    out["colleges_with_handle"] = conn.execute(
        "SELECT COUNT(DISTINCT aishe_code) FROM college_twitter"
    ).fetchone()[0]
    out["handles_total"] = conn.execute("SELECT COUNT(*) FROM college_twitter").fetchone()[0]
    return out
