# Zlinkedin_db.py
import sqlite3
import re
import os
import hashlib
from datetime import datetime
from Zlinkedin_config import (
    COMMENTS_DB, CONGRATS_DB, LIKES_DB, POSTS_DB, CONNECTIONS_DB, COLLEGES_DB, JOBS_DB, FAQ_DB, logger, PROFILE_NAME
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
    
    json_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "config", "linkedin_limits.json")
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
    conn.execute("""CREATE TABLE IF NOT EXISTS cycle_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        local_time TEXT,
        jobs_processed INTEGER,
        applied INTEGER,
        skipped INTEGER,
        failed INTEGER
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS pagination_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        current_page INTEGER NOT NULL DEFAULT 1,
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS easy_apply_resume (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        next_page INTEGER NOT NULL DEFAULT 1,
        next_keyword TEXT,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_by TEXT
    )""")
    conn.commit()
    _ensure_job_account_column(conn)
    # Seed Page 1 as complete on first ever run so next run starts at Page 2
    if not conn.execute("SELECT id FROM pagination_state WHERE id=1").fetchone():
        conn.execute("INSERT INTO pagination_state (id, current_page) VALUES (1, 2)")
        conn.commit()
        logger.info("  📄 pagination_state initialised — starting from Page 2 (Page 1 already processed)")
    return conn


def _ensure_job_account_column(conn):
    """Remember which LinkedIn account submitted each application."""
    try:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(job_applications)")]
        if "applied_by" not in cols:
            conn.execute("ALTER TABLE job_applications ADD COLUMN applied_by TEXT")
            conn.commit()
    except Exception as e:
        logger.warning(f"applied_by column check failed: {e}")


def get_easy_apply_resume(conn):
    """Return (next_page, next_keyword, updated_by) for the shared Easy Apply cursor."""
    try:
        row = conn.execute(
            "SELECT next_page, next_keyword, updated_by FROM easy_apply_resume WHERE id=1"
        ).fetchone()
        if not row:
            return 1, None, None
        return row[0] or 1, row[1] or None, row[2]
    except Exception as e:
        logger.warning(f"get_easy_apply_resume DB error: {e}")
        return 1, None, None


def save_easy_apply_resume(conn, next_page, next_keyword, account):
    """Move the shared Easy Apply cursor forward.

    The original Firefox account may set the cursor only while it still owns it.
    Once the second account has taken the cursor, the original account keeps
    searching its own start page and does not pull this cursor backward.
    """
    if not conn:
        return
    try:
        account = (account or "primary").strip() or "primary"
        existing = conn.execute(
            "SELECT updated_by FROM easy_apply_resume WHERE id=1"
        ).fetchone()
        if existing and account == "primary" and existing[0] not in (None, "", "primary"):
            print(
                "Easy Apply resume cursor belongs to the other LinkedIn account. "
                "This run will not move it."
            )
            return
        keyword = (next_keyword or "").strip() or None
        page = int(next_page) if next_page else 1
        if existing:
            conn.execute(
                """UPDATE easy_apply_resume
                   SET next_page=?, next_keyword=?, updated_at=CURRENT_TIMESTAMP, updated_by=?
                   WHERE id=1""",
                (page, keyword, account),
            )
        else:
            conn.execute(
                """INSERT INTO easy_apply_resume (id, next_page, next_keyword, updated_by)
                   VALUES (1, ?, ?, ?)""",
                (page, keyword, account),
            )
        conn.commit()
        print(
            f"Easy Apply resume saved by {account}: page {page}, "
            f"keyword {keyword or 'first keyword in the cycle'}."
        )
    except Exception as e:
        logger.warning(f"save_easy_apply_resume DB error: {e}")


def get_next_page(conn):
    """Return the next search-results page number to process (1-based)."""
    try:
        row = conn.execute("SELECT current_page FROM pagination_state WHERE id=1").fetchone()
        return row[0] if row else 1
    except Exception as e:
        logger.warning(f"get_next_page DB error: {e}")
        return 1


def advance_page(conn, max_page=100):
    """Increment the stored page counter after a successful run. Wraps at max_page."""
    try:
        current = get_next_page(conn)
        next_p = (current % max_page) + 1
        conn.execute(
            "UPDATE pagination_state SET current_page=?, last_updated=CURRENT_TIMESTAMP WHERE id=1",
            (next_p,)
        )
        conn.commit()
        logger.info(f"  📄 Page {current} processed — next run will use Page {next_p}")
        return next_p
    except Exception as e:
        logger.warning(f"advance_page DB error: {e}")


def already_applied(conn, job_id):
    if not conn:
        return False
    try:
        if job_id:
            row = conn.execute("SELECT status FROM job_applications WHERE job_id=?", (job_id,)).fetchone()
            if row:
                status = (row[0] or "").strip()
                # Only a successful submit counts as done. Failed/skipped rows must be
                # retryable — otherwise Easy Apply cycles skip every previously seen card.
                if status.startswith("applied"):
                    return True
                if status in ("manual_intervention", "already-applied", "skipped-already-applied"):
                    return True
                return False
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

def record_job_application(conn, job_id, job_url, title, company, status, account=None):
    if not conn:
        return
    try:
        _ensure_job_account_column(conn)
        account = (account or os.environ.get("LINKEDIN_JOBS_ACCOUNT") or "primary").strip() or "primary"
        existing = conn.execute("SELECT id FROM job_applications WHERE job_id=?", (job_id,)).fetchone()
        if existing:
            conn.execute(
                """UPDATE job_applications
                   SET job_url=?, title=?, company=?, status=?, applied_by=?, applied_at=CURRENT_TIMESTAMP
                   WHERE job_id=?""",
                (job_url, title, company, status, account, job_id)
            )
        else:
            conn.execute(
                """INSERT INTO job_applications
                   (job_id, job_url, title, company, status, applied_by)
                   VALUES (?,?,?,?,?,?)""",
                (job_id, job_url, title, company, status, account)
            )
        conn.commit()
        if status and status.startswith("applied"):
            try:
                import sqlite3
                _shared = os.path.abspath(
                    os.path.join(os.path.dirname(__file__), "..", "..", "..")
                )
                db_path = os.path.join(_shared, "CRM", "Configs", "common_exclusions.db")
                if not os.path.exists(db_path):
                    db_path = r"E:\Claudes\CRM\Configs\common_exclusions.db"
                if os.path.exists(db_path) and company and company.strip() not in ["Unknown Company", "Unknown", ""]:
                    with sqlite3.connect(db_path) as c_conn:
                        c_conn.execute("INSERT INTO company_apply_counts (company_name, apply_count) VALUES (?, 1) ON CONFLICT(company_name) DO UPDATE SET apply_count=apply_count+1", (company.strip(),))
                        c_conn.commit()
            except Exception as ex:
                pass
    except Exception as e:
        logger.error(f"record_job_application DB error: {e}")



# ══════════════════════════════════════════════════════════════════════════════
# SHARED FAQ DATABASE  (cross-platform: LinkedIn, Naukri, Indeed, Monster …)
# source column is for information only — answers are reused across all sites.
# ══════════════════════════════════════════════════════════════════════════════

def init_faq_db():
    conn = sqlite3.connect(FAQ_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS job_faq (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            question    TEXT    NOT NULL,
            answer      TEXT    NOT NULL,
            q_type      TEXT    DEFAULT 'text',
            options     TEXT    DEFAULT '',
            source      TEXT    DEFAULT 'unknown',
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_faq_question ON job_faq (question)")
    conn.commit()
    return conn


def get_faq_answer(question):
    if not question:
        return None, None
    try:
        conn = sqlite3.connect(FAQ_DB)
        row = conn.execute("SELECT answer, source FROM job_faq WHERE question = ?", (question,)).fetchone()
        conn.close()
        if row:
            return row[0], row[1]
    except Exception as e:
        logger.warning(f"get_faq_answer DB error: {e}")
    return None, None


def get_all_faq_questions():
    try:
        conn = sqlite3.connect(FAQ_DB)
        rows = conn.execute("SELECT question, answer FROM job_faq WHERE answer != 'PLACEHOLDER' AND answer != ''").fetchall()
        conn.close()
        return {r[0]: r[1] for r in rows}
    except Exception as e:
        logger.warning(f"get_all_faq_questions DB error: {e}")
    return {}


def save_faq_answer(question, answer, q_type="text", options=None, source="unknown"):
    if not question or not answer:
        return
    bad_phrases = ["unable", "not handled", "have not handled", "cannot provide", "don't have", "based on my cv, i have not"]
    if any(p in answer.lower() for p in bad_phrases):
        return
    opts_str = ",".join(options) if options else ""
    try:
        conn = sqlite3.connect(FAQ_DB)
        existing = conn.execute("SELECT id, answer FROM job_faq WHERE question = ?", (question,)).fetchone()
        if existing:
            if existing[1] != answer:
                conn.execute(
                    "UPDATE job_faq SET answer=?, q_type=?, options=?, source=?, updated_at=CURRENT_TIMESTAMP WHERE question=?",
                    (answer, q_type, opts_str, source, question)
                )
                conn.commit()
                logger.info(f"  FAQ updated [{source}]: {question[:60]}")
        else:
            conn.execute(
                "INSERT INTO job_faq (question, answer, q_type, options, source) VALUES (?,?,?,?,?)",
                (question, answer, q_type, opts_str, source)
            )
            conn.commit()
            logger.info(f"  FAQ saved [{source}]: {question[:60]}")
        conn.close()
    except Exception as e:
        logger.warning(f"save_faq_answer DB error: {e}")
