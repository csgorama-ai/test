"""SQLite tables + helpers for Indian government X (Twitter) handles and their public profiles."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS search_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL UNIQUE,
    query_group TEXT,                    -- national | state template name
    state TEXT,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | done
    results INTEGER NOT NULL DEFAULT 0,
    new_handles INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    searched_at TEXT
);

CREATE TABLE IF NOT EXISTS x_handles (
    handle_lc TEXT PRIMARY KEY,
    handle TEXT NOT NULL,                -- as written (case kept)
    display_name TEXT,
    category TEXT,                       -- official | person | media
    is_education INTEGER NOT NULL DEFAULT 0,
    is_skill INTEGER NOT NULL DEFAULT 0,
    is_ias INTEGER NOT NULL DEFAULT 0,
    hits INTEGER NOT NULL DEFAULT 0,     -- results that showed this handle
    state TEXT,                          -- state of the first query that found it
    profile_url TEXT NOT NULL,
    sample_text TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS handle_evidence (
    handle_lc TEXT NOT NULL,
    url TEXT NOT NULL,
    source TEXT NOT NULL,                -- author | mention
    query_id INTEGER,
    text TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (handle_lc, url, source),
    FOREIGN KEY (handle_lc) REFERENCES x_handles(handle_lc),
    FOREIGN KEY (query_id) REFERENCES search_queries(id)
);

-- Public profile from the logged-out x.com page (x_profile.py); one row per handle
CREATE TABLE IF NOT EXISTS x_profiles (
    handle_lc TEXT PRIMARY KEY,
    status TEXT NOT NULL,                -- ok | not_found | suspended / other X status | failed
    screen_name TEXT,
    name TEXT,
    description TEXT,
    location TEXT,
    website TEXT,
    bio_links TEXT,                      -- other links in the bio, '; ' separated
    followers INTEGER,
    following INTEGER,
    posts INTEGER,
    joined TEXT,                         -- YYYY-MM-DD
    verified_type TEXT,                  -- Government (grey badge) | Business | NULL
    is_blue_verified INTEGER,
    is_protected INTEGER,
    image_shape TEXT,                    -- Square = organisation / Circle = person
    affiliate_label TEXT,
    avatar_url TEXT,
    banner_url TEXT,
    rest_id TEXT,
    last_error TEXT,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (handle_lc) REFERENCES x_handles(handle_lc)
);

CREATE INDEX IF NOT EXISTS idx_search_queries_status ON search_queries(status);
CREATE INDEX IF NOT EXISTS idx_x_handles_category ON x_handles(category);
CREATE INDEX IF NOT EXISTS idx_x_profiles_status ON x_profiles(status);
"""

PROFILE_FIELDS = (
    "status", "screen_name", "name", "description", "location", "website", "bio_links", "followers",
    "following", "posts", "joined", "verified_type", "is_blue_verified", "is_protected", "image_shape",
    "affiliate_label", "avatar_url", "banner_url", "rest_id",
)


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.executescript(SCHEMA)
    return conn


def queue_queries(conn: sqlite3.Connection, queries: Iterable[tuple[str, str, str]]) -> int:
    """queries: (query, group, state). Returns newly added."""
    before = conn.execute("SELECT COUNT(*) FROM search_queries").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO search_queries (query, query_group, state) VALUES (?, ?, ?)",
        list(queries),
    )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM search_queries").fetchone()[0] - before


def pending_queries(conn: sqlite3.Connection, groups: Optional[list[str]] = None) -> list[sqlite3.Row]:
    extra, params = "", []
    if groups:
        extra = f" AND query_group IN ({','.join('?' * len(groups))})"
        params = list(groups)
    return conn.execute(
        f"SELECT * FROM search_queries WHERE status = 'pending' {extra} ORDER BY id", params
    ).fetchall()


def finish_query(conn: sqlite3.Connection, query_id: int, results: int, new_handles: int) -> None:
    conn.execute(
        "UPDATE search_queries SET status = 'done', results = ?, new_handles = ?, last_error = NULL, "
        "searched_at = datetime('now') WHERE id = ?",
        (results, new_handles, query_id),
    )
    conn.commit()


def fail_query(conn: sqlite3.Connection, query_id: int, error: str) -> None:
    conn.execute("UPDATE search_queries SET last_error = ? WHERE id = ?", (error[:300], query_id))
    conn.commit()


def save_handle(conn: sqlite3.Connection, h: dict[str, Any], query_id: int, state: str) -> bool:
    """Insert or merge one handle sighting. Returns True when the handle is new."""
    lc = h["handle"].lower()
    new = conn.execute("SELECT 1 FROM x_handles WHERE handle_lc = ?", (lc,)).fetchone() is None
    ev = conn.execute(
        "INSERT OR IGNORE INTO handle_evidence (handle_lc, url, source, query_id, text) VALUES (?, ?, ?, ?, ?)",
        (lc, h["url"], h["source"], query_id, h.get("text", "")[:500]),
    ).rowcount
    if new:
        conn.execute(
            """
            INSERT INTO x_handles (handle_lc, handle, display_name, category, is_education, is_skill,
                                   is_ias, hits, state, profile_url, sample_text, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, datetime('now'))
            """,
            (lc, h["handle"], h.get("display_name") or None, h["category"], h["is_education"],
             h["is_skill"], h["is_ias"], state or None, f"https://x.com/{h['handle']}",
             h.get("text", "")[:500]),
        )
    elif ev:
        conn.execute(
            """
            UPDATE x_handles SET hits = hits + 1,
                category = CASE WHEN category = 'person' THEN ? ELSE category END,
                display_name = COALESCE(display_name, ?),
                is_education = MAX(is_education, ?), is_skill = MAX(is_skill, ?), is_ias = MAX(is_ias, ?),
                updated_at = datetime('now')
            WHERE handle_lc = ?
            """,
            (h["category"], h.get("display_name") or None, h["is_education"], h["is_skill"], h["is_ias"], lc),
        )
    return new


def pending_profiles(conn: sqlite3.Connection, retry_failed: bool = False) -> list[str]:
    """Handles with no profile yet (and, with retry_failed, those whose fetch failed)."""
    extra = " OR p.status = 'failed'" if retry_failed else ""
    return [r[0] for r in conn.execute(
        f"""
        SELECT h.handle FROM x_handles h LEFT JOIN x_profiles p ON p.handle_lc = h.handle_lc
        WHERE p.handle_lc IS NULL{extra}
        ORDER BY h.hits DESC, h.found_at
        """
    )]


def save_profile(conn: sqlite3.Connection, handle: str, profile: dict[str, Any]) -> None:
    cols = ", ".join(PROFILE_FIELDS)
    conn.execute(
        f"""
        INSERT OR REPLACE INTO x_profiles (handle_lc, {cols}, last_error, fetched_at)
        VALUES (?, {', '.join('?' * len(PROFILE_FIELDS))}, ?, datetime('now'))
        """,
        (handle.lower(), *(profile.get(f) for f in PROFILE_FIELDS), profile.get("error")),
    )
    if profile.get("status") == "ok" and profile.get("name"):
        conn.execute(
            "UPDATE x_handles SET display_name = ?, updated_at = datetime('now') WHERE handle_lc = ?",
            (profile["name"], handle.lower()),
        )
    conn.commit()


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {
        f"queries_{s}": n for s, n in conn.execute("SELECT status, COUNT(*) FROM search_queries GROUP BY 1")
    }
    out["handles_total"] = conn.execute("SELECT COUNT(*) FROM x_handles").fetchone()[0]
    for cat, n in conn.execute("SELECT category, COUNT(*) FROM x_handles GROUP BY 1 ORDER BY 2 DESC"):
        out[f"handles_{cat}"] = n
    out["handles_education"] = conn.execute("SELECT COUNT(*) FROM x_handles WHERE is_education = 1").fetchone()[0]
    out["handles_skill"] = conn.execute("SELECT COUNT(*) FROM x_handles WHERE is_skill = 1").fetchone()[0]
    out["handles_ias"] = conn.execute("SELECT COUNT(*) FROM x_handles WHERE is_ias = 1").fetchone()[0]
    for status, n in conn.execute("SELECT status, COUNT(*) FROM x_profiles GROUP BY 1 ORDER BY 2 DESC"):
        out[f"profiles_{status}"] = n
    out["profiles_govt_badge"] = conn.execute(
        "SELECT COUNT(*) FROM x_profiles WHERE verified_type = 'Government'"
    ).fetchone()[0]
    return out
