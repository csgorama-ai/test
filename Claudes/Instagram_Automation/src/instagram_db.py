# instagram_db.py
# SQLite persistence for Instagram_Automation.
# Tracks every post URL that has been commented on so the same post is
# never commented on again, even across runs, resets or profile shuffles.
import sqlite3
from datetime import datetime
from Zinstagram_config import COMMENTS_DB, logger


def init_comments_db():
    """Open (creating if needed) the comments DB and return the connection."""
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS instagram_comments (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            handle       TEXT,
            post_url     TEXT UNIQUE,
            emoji        TEXT,
            ai_comment   TEXT,
            commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    logger.info(f"  📁 Comments DB: {COMMENTS_DB}")
    return conn


def post_already_commented(conn, post_url: str) -> bool:
    """True if this exact post URL has been commented on in a previous run."""
    if not conn or not post_url:
        return False
    try:
        return bool(conn.execute(
            "SELECT id FROM instagram_comments WHERE post_url=?", (post_url,)
        ).fetchone())
    except Exception as e:
        logger.warning(f"  ⚠️  DB check failed for {post_url[:60]}: {e}")
    return False


def record_comment(conn, handle: str, post_url: str, emoji: str = "", ai_comment: str = ""):
    """Record a successfully posted comment so the post is never commented again."""
    if not conn or not post_url:
        return
    try:
        conn.execute(
            "INSERT OR IGNORE INTO instagram_comments "
            "(handle, post_url, emoji, ai_comment, commented_at) VALUES (?,?,?,?,?)",
            (handle, post_url, emoji, ai_comment,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️  Could not record comment for @{handle}: {e}")


def commented_count(conn) -> int:
    """Total posts commented on across all runs."""
    try:
        return conn.execute("SELECT COUNT(*) FROM instagram_comments").fetchone()[0]
    except Exception:
        return 0
