# Zhiring_db.py
import re
import hashlib
import sqlite3
from datetime import datetime, timedelta

from Zhiring_config import logger, HIRING_DB, SAME_EMAIL_COOLDOWN_DAYS


def init_hiring_db():
    conn = sqlite3.connect(HIRING_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS applied_jobs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            post_key      TEXT UNIQUE,
            post_url      TEXT,
            post_hash     TEXT,
            source        TEXT,
            author        TEXT,
            job_title     TEXT,
            company       TEXT,
            location      TEXT,
            apply_email   TEXT,
            subject       TEXT,
            body          TEXT,
            cv_file       TEXT,
            post_text     TEXT,
            applied_at    TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS processed_posts (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            post_key      TEXT UNIQUE,
            post_url      TEXT,
            post_hash     TEXT,
            source        TEXT,
            status        TEXT,
            reason        TEXT,
            emails        TEXT,
            job_title     TEXT,
            processed_at  TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS post_links (
            short_url     TEXT PRIMARY KEY,
            post_key      TEXT,
            linked_at     TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS run_state (
            key           TEXT PRIMARY KEY,
            value         TEXT,
            updated_at    TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scanned_job_emails (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            post_key        TEXT,
            post_hash       TEXT,
            post_url        TEXT,
            email           TEXT,
            job_title       TEXT,
            job_description TEXT,
            source          TEXT,
            scanned_at      TEXT,
            UNIQUE(post_hash, email, job_title)
        )
    """)
    existing = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'scanned_job_emails'"
    ).fetchone()
    if existing and "job_title)" not in (existing[0] or "").replace(" ", ""):
        conn.execute("ALTER TABLE scanned_job_emails RENAME TO scanned_job_emails_old")
        conn.execute("""
            CREATE TABLE scanned_job_emails (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                post_key        TEXT,
                post_hash       TEXT,
                post_url        TEXT,
                email           TEXT,
                job_title       TEXT,
                job_description TEXT,
                source          TEXT,
                scanned_at      TEXT,
                UNIQUE(post_hash, email, job_title)
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO scanned_job_emails
            (post_key, post_hash, post_url, email, job_title, job_description, source, scanned_at)
            SELECT post_key, post_hash, post_url, email, job_title, job_description, source, scanned_at
            FROM scanned_job_emails_old
        """)
        conn.execute("DROP TABLE scanned_job_emails_old")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_applied_hash ON applied_jobs(post_hash)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_applied_email ON applied_jobs(apply_email)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_processed_hash ON processed_posts(post_hash)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_scanned_email ON scanned_job_emails(email)")
    conn.commit()
    return conn


def get_post_key(post_url: str) -> str:
    """Stable key for a post: the numeric activity/ugcPost id, so /posts/... and
    /feed/update/urn:li:activity:... links of the same post collapse to one key."""
    url = (post_url or "").strip()
    m = re.search(r"(?:activity|ugcPost|share)[-:](\d{10,25})|groupPost:\d+-(\d{10,25})", url)
    if m:
        return m.group(1) or m.group(2)
    return url.split("?")[0].rstrip("/").lower()


def get_post_hash(post_text: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", "", (post_text or "").lower())[:1500]
    return hashlib.sha1(norm.encode("utf-8")).hexdigest() if norm else ""


def _normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def _short_url(post_url: str) -> str:
    """Short link as stored in post_links (lnkd.in codes are case-sensitive, so not lowercased)."""
    return (post_url or "").strip().split("?")[0].rstrip("/")


def record_post_link(conn, short_url: str, resolved_url: str):
    """Remember which post a short link (lnkd.in/p/...) resolved to, so the next cycle can
    recognise an already-handled post from its short link without opening it."""
    key = get_post_key(resolved_url)
    if not key.isdigit() or get_post_key(short_url).isdigit():
        return
    try:
        conn.execute("INSERT OR REPLACE INTO post_links (short_url, post_key, linked_at) VALUES (?, ?, ?)",
                     (_short_url(short_url), key, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to record post link: {e}")


def is_post_already_handled(conn, post_url: str, post_text: str = "") -> tuple[bool, str]:
    """True if the post was already applied to or already evaluated (skipped) in a past cycle."""
    key = get_post_key(post_url)
    try:
        keys = [key]
        if not key.isdigit():
            row = conn.execute("SELECT post_key FROM post_links WHERE short_url = ?", (_short_url(post_url),)).fetchone()
            if row:
                keys.append(row[0])
        for k in keys:
            row = conn.execute("SELECT applied_at FROM applied_jobs WHERE post_key = ?", (k,)).fetchone()
            if row:
                return True, f"already applied on {row[0]}"
            row = conn.execute("SELECT status, processed_at FROM processed_posts WHERE post_key = ?", (k,)).fetchone()
            if row:
                return True, f"already evaluated ({row[0]}) on {row[1]}"
        post_hash = get_post_hash(post_text)
        if post_hash:
            row = conn.execute("SELECT applied_at FROM applied_jobs WHERE post_hash = ?", (post_hash,)).fetchone()
            if row:
                return True, f"same post text already applied on {row[0]}"
            row = conn.execute("SELECT status, processed_at FROM processed_posts WHERE post_hash = ?", (post_hash,)).fetchone()
            if row:
                return True, f"same post text already evaluated ({row[0]}) on {row[1]}"
    except Exception as e:
        logger.warning(f"  ⚠️ DB duplicate check failed: {e}")
    return False, ""


def already_applied_to_job(conn, apply_email: str, job_title: str) -> tuple[bool, str]:
    """True if we already emailed this address for the same (normalized) job title."""
    email = (apply_email or "").strip().lower()
    title = _normalize_title(job_title)
    if not email:
        return False, ""
    try:
        for applied_title, applied_at in conn.execute(
            "SELECT job_title, applied_at FROM applied_jobs WHERE lower(apply_email) = ?", (email,)
        ).fetchall():
            if title and _normalize_title(applied_title) == title:
                return True, f"already applied to '{applied_title}' at {email} on {applied_at}"
    except Exception as e:
        logger.warning(f"  ⚠️ DB job duplicate check failed: {e}")
    return False, ""


def emailed_recently(conn, apply_email: str, days: int = SAME_EMAIL_COOLDOWN_DAYS) -> tuple[bool, str]:
    """True if an application went to this address today or in the previous days-1 calendar days
    (days=2: an email sent on 9-Oct blocks 9-Oct and 10-Oct; the address is free again on 11-Oct)."""
    email = (apply_email or "").strip().lower()
    if not email or days <= 0:
        return False, ""
    since = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    try:
        row = conn.execute(
            "SELECT job_title, applied_at FROM applied_jobs WHERE lower(apply_email) = ? AND applied_at >= ? "
            "ORDER BY applied_at DESC LIMIT 1", (email, since)
        ).fetchone()
        if row:
            return True, f"already emailed {email} on {row[1]} ('{row[0]}') — {days}-day cooldown"
    except Exception as e:
        logger.warning(f"  ⚠️ DB recent-email check failed: {e}")
    return False, ""


def record_application(conn, post_url, post_text, source, author, verdict, apply_email, subject, body, cv_file):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("""
            INSERT OR REPLACE INTO applied_jobs
            (post_key, post_url, post_hash, source, author, job_title, company, location,
             apply_email, subject, body, cv_file, post_text, applied_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            get_post_key(post_url), post_url, get_post_hash(post_text), source, author,
            verdict.get("job_title", ""), verdict.get("company", ""), verdict.get("location", ""),
            apply_email, subject, body, cv_file, (post_text or "")[:5000], now
        ))
        conn.commit()
        logger.info(f"  💾 Application recorded in DB ({apply_email})")
    except Exception as e:
        logger.error(f"  ❌ Failed to record application: {e}")


def record_scanned_job_emails(conn, post_url, post_text, emails, job_title, job_description, source):
    """Remember every address found while scanning, one row per job.
    The same address is stored again when that person posts another job."""
    post_hash = get_post_hash(post_text)
    if not post_hash:
        return 0
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    post_key = get_post_key(post_url) if post_url else ""
    if post_key and not post_key.isdigit() and post_key == (post_url or "").split("?")[0].rstrip("/").lower():
        post_key = ""
    title = (job_title or "")[:300]
    description = (job_description or "")[:500]
    saved = 0
    try:
        for email in emails or []:
            address = (email or "").strip().lower()
            if not address:
                continue
            conn.execute("""
                INSERT INTO scanned_job_emails
                (post_key, post_hash, post_url, email, job_title, job_description, source, scanned_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(post_hash, email, job_title) DO UPDATE SET
                    post_url = CASE WHEN excluded.post_url != '' THEN excluded.post_url ELSE scanned_job_emails.post_url END,
                    post_key = CASE WHEN excluded.post_key != '' THEN excluded.post_key ELSE scanned_job_emails.post_key END,
                    job_description = CASE WHEN excluded.job_description != '' THEN excluded.job_description ELSE scanned_job_emails.job_description END,
                    source = excluded.source,
                    scanned_at = excluded.scanned_at
            """, (post_key, post_hash, post_url or "", address, title, description, source or "", now))
            saved += 1
        if saved:
            conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to save scanned job email: {e}")
        return 0
    return saved


def update_scanned_job_title(conn, post_url, job_title):
    """Fill the title on addresses already saved for this post (for example after the post is judged)."""
    title = (job_title or "").strip()[:300]
    key = get_post_key(post_url)
    if not title or not key or not key.isdigit():
        return
    try:
        conn.execute(
            "UPDATE scanned_job_emails SET job_title = ? WHERE post_key = ? AND (job_title IS NULL OR job_title = '')",
            (title, key),
        )
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to update scanned job title: {e}")


def record_processed_post(conn, post_url, post_text, source, status, reason="", emails=None, job_title=""):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("""
            INSERT OR REPLACE INTO processed_posts
            (post_key, post_url, post_hash, source, status, reason, emails, job_title, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            get_post_key(post_url), post_url, get_post_hash(post_text), source, status,
            (reason or "")[:500], ", ".join(emails or []), job_title or "", now
        ))
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to record processed post: {e}")


def get_run_state(conn, key: str, default: str = "") -> str:
    try:
        row = conn.execute("SELECT value FROM run_state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default
    except Exception:
        return default


def set_run_state(conn, key: str, value: str):
    try:
        conn.execute("INSERT OR REPLACE INTO run_state (key, value, updated_at) VALUES (?, ?, ?)",
                     (key, value, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to save run state '{key}': {e}")


def count_applications(conn) -> int:
    try:
        return conn.execute("SELECT COUNT(*) FROM applied_jobs").fetchone()[0]
    except Exception:
        return 0
