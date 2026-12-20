# excis_db.py
# Tracks every Excis Instagram post URL that has been commented on so the same
# post is never commented on again across runs.
import sqlite3
from datetime import datetime
from excis_config import COMMENTS_DB, logger


def init_comments_db():
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS excis_comments (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            handle        TEXT,
            post_url      TEXT UNIQUE,
            comment       TEXT,
            post_context  TEXT,
            context_source TEXT,
            commented_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    logger.info(f"  📁 Comments DB: {COMMENTS_DB}")
    return conn


def post_already_commented(conn, post_url: str) -> bool:
    if not conn or not post_url:
        return False
    try:
        return bool(conn.execute(
            "SELECT id FROM excis_comments WHERE post_url=?", (post_url,)
        ).fetchone())
    except Exception as e:
        logger.warning(f"  ⚠️  DB check failed for {post_url[:60]}: {e}")
    return False


def get_recent_comment_bodies(conn, limit=5):
    if not conn:
        return []
    try:
        rows = conn.execute(
            "SELECT comment FROM excis_comments GROUP BY comment ORDER BY MAX(id) DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []


def record_comment(conn, handle: str, post_url: str, comment: str,
                   post_context: str = "", context_source: str = ""):
    if not conn or not post_url:
        return
    try:
        conn.execute(
            "INSERT OR IGNORE INTO excis_comments "
            "(handle, post_url, comment, post_context, context_source, commented_at) "
            "VALUES (?,?,?,?,?,?)",
            (handle, post_url, comment, post_context, context_source,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
        )
        conn.commit()
        logger.info(f"  💾 Recorded comment in DB for {post_url}")
    except Exception as e:
        logger.warning(f"  ⚠️  Could not record comment for @{handle}: {e}")


def commented_count(conn) -> int:
    try:
        return conn.execute("SELECT COUNT(*) FROM excis_comments").fetchone()[0]
    except Exception:
        return 0
