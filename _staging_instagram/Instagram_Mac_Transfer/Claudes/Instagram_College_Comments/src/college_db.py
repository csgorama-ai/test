# college_db.py
import sqlite3
from datetime import datetime, timedelta
from college_config import COMMENTS_DB, logger


def init_comments_db():
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS college_comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT, handle TEXT,
        college_name TEXT, post_url TEXT UNIQUE, comment TEXT,
        variant_source TEXT,
        commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS college_skips (
        handle TEXT PRIMARY KEY, college_name TEXT, reason TEXT,
        checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS college_messages (
        handle TEXT PRIMARY KEY,
        college_name TEXT,
        message TEXT,
        messaging_went_through INTEGER NOT NULL DEFAULT 0,
        status TEXT,
        messaged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    existing = {row[1] for row in conn.execute("PRAGMA table_info(college_comments)")}
    for column in ("comment_style", "post_caption"):
        if column not in existing:
            conn.execute(f"ALTER TABLE college_comments ADD COLUMN {column} TEXT")
    conn.commit()
    return conn


def record_college_skip(conn, handle, college_name, reason):
    """Remember a college that could not be commented on (no posts, private, missing) so it is not revisited every run."""
    if not conn:
        return
    try:
        conn.execute(
            "INSERT OR REPLACE INTO college_skips (handle, college_name, reason, checked_at) VALUES (?,?,?,?)",
            (handle, college_name, reason, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️  Could not record skip for @{handle}: {e}")


def college_skipped_recently(conn, handle, days, not_found_days=None, comments_limited_days=None):
    """Return the skip reason if this college was skipped within the last `days` days
    (`not_found_days` for 'profile not found'), else None.

    'comments limited' is recorded for status but never blocks a later run — we retry after following.
    comments_limited_days is accepted for call-site compatibility and ignored.
    """
    if not conn:
        return None
    try:
        row = conn.execute(
            "SELECT reason, checked_at FROM college_skips WHERE handle=?", (handle,)
        ).fetchone()
        if not row:
            return None
        reason, checked_at = row
        if reason == "comments limited":
            return None
        if not_found_days and reason == "profile not found":
            limit_days = not_found_days
        else:
            limit_days = days
        cutoff = (datetime.now() - timedelta(days=limit_days)).strftime('%Y-%m-%d %H:%M:%S')
        return reason if checked_at >= cutoff else None
    except Exception:
        return None


def college_commented_recently(conn, handle, days):
    """True if we commented on any post of this college within the last `days` days."""
    if not conn:
        return False
    try:
        cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
        return bool(conn.execute(
            "SELECT id FROM college_comments WHERE handle=? AND commented_at >= ?", (handle, cutoff)
        ).fetchone())
    except Exception as e:
        logger.warning(f"  ⚠️  DB check failed for @{handle}: {e}")
    return False


def post_already_commented(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return bool(conn.execute(
            "SELECT id FROM college_comments WHERE post_url=?", (post_url,)
        ).fetchone())
    except Exception:
        return False


def get_recent_comment_bodies(conn, limit=5):
    """Most recent distinct posted comments (newest first) — fed to the AI as 'do not repeat'."""
    if not conn:
        return []
    try:
        rows = conn.execute(
            "SELECT comment FROM college_comments GROUP BY comment ORDER BY MAX(id) DESC LIMIT ?", (limit,)
        ).fetchall()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []


def get_recent_comment_styles(conn, limit=2):
    """Style keys of the most recent posted comments (newest first) — so the next comment uses a different style."""
    if not conn:
        return []
    try:
        rows = conn.execute(
            "SELECT comment_style FROM college_comments WHERE comment_style IS NOT NULL AND comment_style != '' "
            "ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def record_comment(conn, handle, college_name, post_url, comment, variant_source, comment_style="", post_caption=""):
    if not conn:
        return
    try:
        conn.execute(
            "INSERT OR IGNORE INTO college_comments "
            "(handle, college_name, post_url, comment, variant_source, comment_style, post_caption, commented_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (handle, college_name, post_url, comment, variant_source, comment_style, post_caption,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        conn.execute("DELETE FROM college_skips WHERE handle=?", (handle,))
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️  Could not record comment for @{handle}: {e}")


def get_skip_reason(conn, handle):
    """Return the latest recorded skip reason for this college, or None."""
    if not conn:
        return None
    try:
        row = conn.execute(
            "SELECT reason FROM college_skips WHERE handle=?", (handle,)
        ).fetchone()
        return row[0] if row else None
    except Exception:
        return None


def college_message_succeeded(conn, handle):
    """True if a DM to this college was recorded as successfully sent."""
    if not conn:
        return False
    try:
        return bool(conn.execute(
            "SELECT 1 FROM college_messages WHERE handle=? AND messaging_went_through=1",
            (handle,)
        ).fetchone())
    except Exception:
        return False


def college_already_messaged(conn, handle):
    """True if this college was already attempted for DMs (success or failure) — advances the sequence."""
    if not conn:
        return False
    try:
        return bool(conn.execute(
            "SELECT 1 FROM college_messages WHERE handle=?", (handle,)
        ).fetchone())
    except Exception:
        return False


def record_college_message(conn, handle, college_name, message, went_through, status):
    """Upsert DM attempt — messaging_went_through=1 means the send appeared to succeed."""
    if not conn:
        return
    try:
        conn.execute(
            "INSERT INTO college_messages "
            "(handle, college_name, message, messaging_went_through, status, messaged_at) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(handle) DO UPDATE SET "
            "college_name=excluded.college_name, "
            "message=excluded.message, "
            "messaging_went_through=excluded.messaging_went_through, "
            "status=excluded.status, "
            "messaged_at=excluded.messaged_at",
            (handle, college_name, message, 1 if went_through else 0, status,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️  Could not record message status for @{handle}: {e}")


def get_recent_message_bodies(conn, limit=5):
    """Recent successfully sent DMs (newest first) — used so AI intros stay varied."""
    if not conn:
        return []
    try:
        rows = conn.execute(
            "SELECT message FROM college_messages WHERE messaging_went_through=1 "
            "AND message IS NOT NULL AND message != '' "
            "ORDER BY messaged_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []
