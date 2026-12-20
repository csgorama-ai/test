# Zlinkedin_db.py
import sqlite3
import re
import os
import hashlib
from datetime import datetime
from Zlinkedin_config import (
    COMMENTS_DB, CONGRATS_DB, LIKES_DB, POSTS_DB, CONNECTIONS_DB, COLLEGES_DB, JOBS_DB, logger, PROFILE_NAME
)

def should_skip_referral_for_author(author_name):
    """
    Checks if the given author's name exists in the sent_connections database.
    If yes, we skip any automated referral notes / second comments for this author.
    """
    if not author_name or author_name == "Unknown":
        return False
    try:
        import sqlite3
        import re
        
        # Clean the author name just in case (remove suffix, middle dots, connection degree)
        clean_author = author_name.strip()
        clean_author = re.split(r'\s*[\u00b7\u2022\.\-]\s*|\s{2,}', clean_author)[0].strip()
        clean_author = re.sub(r'\s*[\u00b7\u2022\.\-]\s*(?:1st|2nd|3rd\+).*', '', clean_author, flags=re.IGNORECASE)
        
        conn_temp = sqlite3.connect(CONNECTIONS_DB)
        cursor_temp = conn_temp.cursor()
        
        # Check by clean name matching (exact and case-insensitive check)
        cursor_temp.execute("SELECT id FROM sent_connections WHERE LOWER(name) = ? OR LOWER(name) LIKE ?", (clean_author.lower(), f"%{clean_author.lower()}%"))
        row = cursor_temp.fetchone()
        conn_temp.close()
        if row:
            return True
    except Exception as e:
        logger.warning(f"Error checking connections db for author referral bypass: {e}")
    return False



def init_comments_db():
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_commented_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        second_comment_status TEXT,
        commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(ai_commented_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("comment_mode","TEXT"),("second_comment_status","TEXT"),
                     ("commented_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE ai_commented_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_commented(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url and conn.execute(
            "SELECT id FROM ai_commented_posts WHERE post_url=?", (post_url,)
        ).fetchone():
            return True
        if post_text and len(post_text) > 30:
            prefix = post_text[:100]
            for (db_text,) in conn.execute(
                "SELECT post_text FROM ai_commented_posts ORDER BY id DESC LIMIT 500"
            ).fetchall():
                if db_text and len(db_text) > 30 and db_text[:100] == prefix:
                    return True
    except Exception:
        pass
    return False


def record_comment(conn, post_url, author, post_text, comment, comment_mode=None, second_comment_status=None):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO ai_commented_posts (post_url,author,post_text,comment,profile_key,comment_mode,second_comment_status) VALUES (?,?,?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME, comment_mode, second_comment_status)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_comment DB error: {e}")



def init_congrats_db():
    conn = sqlite3.connect(CONGRATS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS congratulated_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        congratulated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(congratulated_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("congratulated_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE congratulated_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def init_connections_db():
    conn = sqlite3.connect(CONNECTIONS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS sent_connections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        headline TEXT,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        message TEXT
    )""")
    conn.commit()
    return conn


def init_colleges_db():
    conn = sqlite3.connect(COLLEGES_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS colleges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT UNIQUE,
        imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        exclude INTEGER DEFAULT 0
    )""")
    # Check if exclude column exists, if not, add it
    try:
        conn.execute("ALTER TABLE colleges ADD COLUMN exclude INTEGER DEFAULT 0")
        conn.commit()
    except sqlite3.OperationalError:
        pass
    conn.commit()
    return conn



def _text_hash(text):
    """Short MD5 hash of post text used as a fallback dedup key."""
    if not text:
        return ""
    return "texthash_" + hashlib.md5(text[:300].encode("utf-8", errors="replace")).hexdigest()[:16]


def already_congratulated(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url:
            if conn.execute(
                "SELECT id FROM congratulated_posts WHERE post_url=?", (post_url,)
            ).fetchone():
                return True
        # Also check by text hash so posts without a URL aren't re-congratulated
        th = _text_hash(post_text)
        if th:
            if conn.execute(
                "SELECT id FROM congratulated_posts WHERE post_url=?", (th,)
            ).fetchone():
                return True
        return False
    except Exception:
        return False


def record_congratulation(conn, post_url, author, post_text, comment):
    if not conn:
        return
    # Use text hash as key when URL is missing — ensures dedup works across runs
    key = post_url or _text_hash(post_text) or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO congratulated_posts (post_url,author,post_text,comment,profile_key) VALUES (?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME)
        )
        conn.commit()
        logger.info(f"  💾 Saved to DB — key: {key[:80]}")
    except Exception as e:
        logger.error(f"record_congratulation DB error: {e}")



def init_likes_db():
    conn = sqlite3.connect(LIKES_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS liked_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, profile_key TEXT,
        liked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(liked_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("profile_key","TEXT"),
                     ("liked_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE liked_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_liked(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM liked_posts WHERE post_url=?", (post_url,)
        ).fetchone() is not None
    except Exception:
        return False


def record_like(conn, post_url, author, post_text):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO liked_posts (post_url,author,post_text,profile_key) VALUES (?,?,?,?)",
            (key, author, (post_text or "")[:500], PROFILE_NAME)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_like DB error: {e}")



def load_post_for_today():
    """Load today's post content from the SQLite DB by day-of-month.
    If today's post has already been published today, loads the first unused post in the DB."""
    global CURRENT_RUN_POST_DAY
    day = datetime.now().day
    today_str = datetime.now().strftime('%Y-%m-%d')
    CURRENT_RUN_POST_DAY = day
    try:
        conn = sqlite3.connect(POSTS_DB)
        try:
            conn.execute("ALTER TABLE posts ADD COLUMN last_posted_date TEXT")
        except sqlite3.OperationalError:
            pass
            
        row  = conn.execute("SELECT content, last_posted_date FROM posts WHERE day=?", (day,)).fetchone()
        
        # If it hasn't been posted today, check duplication
        if row and row[1] != today_str:
            if not is_content_duplicated(row[0]):
                conn.close()
                logger.info(f"  📅 Loaded post for day {day} from DB")
                return row[0]

        # If already posted today or duplicate, search for the first day (1-30) that hasn't been posted
        for offset in range(1, 31):
            candidate_day = ((day - 1 + offset) % 30) + 1
            cand = conn.execute("SELECT content, last_posted_date FROM posts WHERE day=?", (candidate_day,)).fetchone()
            if cand and cand[1] is None:
                if not is_content_duplicated(cand[0]):
                    logger.info(f"  📅 Today's post already done. Loading unused post from day {candidate_day} instead.")
                    CURRENT_RUN_POST_DAY = candidate_day
                    conn.close()
                    return cand[0]

        # Fallback: Find the oldest published post
        logger.info("  ⚠️ All posts in DB have been published. Searching for the oldest published post...")
        oldest = conn.execute("SELECT day, content FROM posts ORDER BY last_posted_date ASC LIMIT 1").fetchone()
        if oldest:
            CURRENT_RUN_POST_DAY = oldest[0]
            conn.close()
            return oldest[1]

        conn.close()
        logger.error("  ❌ No post in DB found")
        return None
    except Exception as e:
        logger.error(f"  ❌ Failed to read posts DB: {e}")
        return None

def mark_post_as_done_today():
    global CURRENT_RUN_POST_DAY
    day = CURRENT_RUN_POST_DAY if CURRENT_RUN_POST_DAY is not None else datetime.now().day
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        try:
            conn.execute("ALTER TABLE posts ADD COLUMN last_posted_date TEXT")
        except sqlite3.OperationalError:
            pass
        conn.execute("UPDATE posts SET last_posted_date=? WHERE day=?", (today_str, day))
        conn.commit()
        conn.close()
        logger.info(f"  ✓ Marked DB post for day {day} as published today.")
    except Exception as e:
        logger.error(f"  ❌ Failed to update last_posted_date in DB: {e}")


def check_ai_post_already_done(post_type):
    """Check if an AI-generated post of a specific category was already posted today."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_posts_log (
            post_type TEXT PRIMARY KEY,
            last_posted_date TEXT
        )""")
        conn.commit()
        row = conn.execute("SELECT last_posted_date FROM ai_posts_log WHERE post_type=?", (post_type,)).fetchone()
        conn.close()
        if row and row[0] == today_str:
            return True
    except Exception as e:
        logger.error(f"  ❌ Failed to check AI posts log: {e}")
    return False


def mark_ai_post_as_done(post_type):
    """Mark an AI-generated post category as published today in SQLite."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_posts_log (
            post_type TEXT PRIMARY KEY,
            last_posted_date TEXT
        )""")
        conn.execute("INSERT OR REPLACE INTO ai_posts_log (post_type, last_posted_date) VALUES (?, ?)", (post_type, today_str))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"  ❌ Failed to update AI posts log: {e}")


def init_posts_history_db():
    """Ensure the history table exists in SQLite to prevent any content repetition."""
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"  ❌ Failed to initialize posts history DB: {e}")


def is_content_duplicated(content):
    """Check if the exact post content hash already exists in published history."""
    if not content:
        return False
    import hashlib
    content_hash = hashlib.md5(content.strip().encode('utf-8', errors='replace')).hexdigest()
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        row = conn.execute("SELECT id FROM published_posts_history WHERE content_hash=?", (content_hash,)).fetchone()
        conn.close()
        return row is not None
    except Exception as e:
        logger.error(f"  ❌ Failed to check content duplication: {e}")
        return False


def record_published_post(post_type, content):
    """Save the published post's content hash to ensure it's never posted again."""
    if not content:
        return
    import hashlib
    content_hash = hashlib.md5(content.strip().encode('utf-8', errors='replace')).hexdigest()
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        conn.execute("INSERT OR IGNORE INTO published_posts_history (post_type, content_hash) VALUES (?, ?)", (post_type, content_hash))
        conn.commit()
        conn.close()
        logger.info(f"  💾 Recorded post in history (type={post_type}, hash={content_hash[:8]})")
    except Exception as e:
        logger.error(f"  ❌ Failed to record published post in history: {e}")


def check_weekly_comment_limit():
    """
    Checks if the number of comments made in the last 7 days exceeds the weekly limit.
    The limit is loaded from 'linkedin_limits.json' in the script directory.
    If the file does not exist, it initializes it with a default limit of 150.
    Supports 'tracking_start_date' configuration to filter out comments before a specific date.
    Returns:
        (bool, int, int): (is_allowed, total_comments, weekly_limit)
    """
    import os
    import json
    import sqlite3
    from datetime import datetime, timedelta
    
    json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_limits.json")
    weekly_limit = 150
    tracking_start_date = None
    if not os.path.exists(json_path):
        try:
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump({"weekly_comment_limit": 150}, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to create linkedin_limits.json: {e}")
    else:
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                weekly_limit = data.get("weekly_comment_limit", 150)
                tracking_start_date = data.get("tracking_start_date")
        except Exception as e:
            logger.warning(f"Failed to read linkedin_limits.json, using default 150: {e}")

    # Build SQL date condition clause
    sql_cond = "commented_at >= datetime('now', '-7 days')"
    params = []
    if tracking_start_date:
        sql_cond += " AND commented_at >= datetime(?)"
        params.append(tracking_start_date + " 00:00:00")

    comments_count = 0
    try:
        conn = sqlite3.connect(COMMENTS_DB)
        conn.execute("CREATE TABLE IF NOT EXISTS ai_commented_posts (id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE, commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        cursor = conn.execute(f"SELECT COUNT(*) FROM ai_commented_posts WHERE {sql_cond}", params)
        comments_count = cursor.fetchone()[0]
        conn.close()
    except Exception as e:
        logger.warning(f"Failed to query comments count from COMMENTS_DB: {e}")

    replies_count = 0
    try:
        conn = sqlite3.connect(CONNECTIONS_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sent_invite_comment_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT, 
                profile_url TEXT UNIQUE, 
                commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor = conn.execute(f"SELECT COUNT(*) FROM sent_invite_comment_replies WHERE {sql_cond}", params)
        replies_count = cursor.fetchone()[0]
        conn.close()
    except Exception as e:
        logger.warning(f"Failed to query replies count from CONNECTIONS_DB: {e}")

    total_comments = comments_count + replies_count
    
    msg_suffix = " (last 7 days)"
    if tracking_start_date:
        msg_suffix = f" (since {tracking_start_date})"
    logger.info(f"  📊 Weekly comment count: {total_comments} / {weekly_limit} limit{msg_suffix}")

    if total_comments >= weekly_limit:
        logger.warning(f"  ⚠️ Weekly comment limit reached ({total_comments} >= {weekly_limit})!")
        return False, total_comments, weekly_limit

    return True, total_comments, weekly_limit


def init_jobs_db():
    conn = sqlite3.connect(JOBS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS job_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id TEXT UNIQUE,
        job_url TEXT,
        title TEXT,
        company TEXT,
        status TEXT,
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    return conn

def already_applied(conn, job_id):
    if not conn:
        return False
    try:
        if job_id and conn.execute("SELECT id FROM job_applications WHERE job_id=? AND status IN ('applied-easy', 'applied-external')", (job_id,)).fetchone():
            return True
    except Exception as e:
        logger.error(f"already_applied DB error: {e}")
    return False

def already_applied_by_title(conn, title):
    if not conn or not title or title == "Unknown Title":
        return False
    try:
        if conn.execute("SELECT id FROM job_applications WHERE title=? AND status IN ('applied-easy', 'applied-external')", (title,)).fetchone():
            return True
    except Exception as e:
        logger.error(f"already_applied_by_title DB error: {e}")
    return False

def record_job_application(conn, job_id, job_url, title, company, status):
    if not conn:
        return
    try:
        existing = conn.execute("SELECT id FROM job_applications WHERE job_id=?", (job_id,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE job_applications SET job_url=?, title=?, company=?, status=?, applied_at=CURRENT_TIMESTAMP WHERE job_id=?",
                (job_url, title, company, status, job_id)
            )
        else:
            conn.execute(
                "INSERT INTO job_applications (job_id, job_url, title, company, status) VALUES (?,?,?,?,?)",
                (job_id, job_url, title, company, status)
            )
        conn.commit()
    except Exception as e:
        logger.error(f"record_job_application DB error: {e}")

