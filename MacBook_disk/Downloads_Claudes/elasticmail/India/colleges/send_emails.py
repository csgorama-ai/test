#!/usr/bin/env python3
"""Send InternSafari college outreach emails via Elastic Email (batches of 100)."""

import sys
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        h_stdin = kernel32.GetStdHandle(-10)
        if h_stdin and h_stdin != -1:
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(h_stdin, ctypes.byref(mode)):
                new_mode = (mode.value & ~0x0040) | 0x0080
                kernel32.SetConsoleMode(h_stdin, new_mode)
    except Exception:
        pass

import argparse
import json
import os
import random
import re
import smtplib
import sqlite3
import time
import urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES
from elastic_verify import (
    DEFAULT_VERIFY_CHUNK,
    VerifyQuotaError,
    is_sendable_gmail_unknown,
    is_sendable_verify_result,
    verify_emails_bulk,
)

import sys as _sys
_ELASTICMAIL_ROOT = Path(__file__).resolve().parents[2]
if str(_ELASTICMAIL_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_ELASTICMAIL_ROOT))
from do_not_email import refresh_and_load_college_block, load_bounce_and_unsubscribe_set
from sync_elastic_bounces import run_bounce_sync
from student_body_csv import (
    CsvStatusStore,
    get_csv_candidates,
    update_csv_status,
)

_NTFY_DIR = Path(__file__).resolve().parents[3] / "ntfy"
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in _sys.path:
    _sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001 — optional phone pings
    def ntfy_notify(*_a, **_k):
        return False

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"

CONSOLE_MAX_LINES = 200
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
DEFAULT_BATCH_SIZE = 100

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 3],
    "milestones": [
        {"every": 100, "pause_seconds": [15, 25]},
    ],
}

# Prefer college/placement contacts when picking one email per college.
PREFERRED_LOCAL_PARTS = (
    "principal", "placement", "tpo", "training", "career", "careers",
    "dean", "director", "registrar", "hod", "vicechancellor", "vc",
)

SKIP_LOCAL_PARTS = (
    "noreply", "no-reply", "donotreply", "abuse", "postmaster", "webmaster",
    "hostmaster", "mailer-daemon", "bounce",
)

BLOCKED_DOMAIN_SUBSTRINGS = (
    "wix", "wixpress", "wixsite", "sentry", "amazonaws", "cloudfront",
    "mailchimp", "sendgrid", "mandrill", "postmarkapp", "mailgun",
    "example.com", "example.org", "example.net", "test.com", "email.com",
    "domain.com", "company.com", "yourdomain", "sentry.io",
)


def load_config(config_path=None, campaign=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if campaign:
        cfg["active_campaign"] = campaign
    return _apply_active_campaign(cfg), path


# Set from the active campaign by load_config (campaign_1 keeps the original table).
TRACKING_TABLE = "email_sent"
AUDIENCE_TABLE = ""
SOURCE_TABLE = ""  # e.g. student_body_emails — overrides faculty_emails audience
SOURCE_CSV = ""  # snapshot CSV — preferred when set (no lock on faculty DB)
SOURCE_ROLE_TAGS: tuple[str, ...] = ()
DISTRICTS = []  # --districts filter (lower-case)
SQLITE_TIMEOUT_S = 60
# Short timeout for per-email tracking writes so a scrape lock cannot freeze the send loop.
SQLITE_TRACK_TIMEOUT_S = 5


def _connect_db(db_path, timeout_s=None):
    timeout = SQLITE_TIMEOUT_S if timeout_s is None else float(timeout_s)
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


CAMPAIGN_CFG = {}


def _apply_active_campaign(cfg):
    """campaigns: {"campaign_1": {...}, "campaign_2": {...}} + active_campaign.

    The active entry is merged over the shared "campaign" block. Each campaign has its
    own tracking_table; audience_table (e.g. "email_sent") limits recipients to those
    successfully sent in that earlier campaign (follow-ups). source_table (e.g.
    student_body_emails) pulls a different contact table instead of faculty_emails.
    source_csv: send + track against a CSV snapshot (safe while scrape holds the DB).
    """
    global TRACKING_TABLE, AUDIENCE_TABLE, SOURCE_TABLE, SOURCE_CSV, SOURCE_ROLE_TAGS, CAMPAIGN_CFG
    campaigns = cfg.get("campaigns") or {}
    active = (cfg.get("active_campaign") or "").strip()
    if campaigns and active:
        if active not in campaigns:
            raise ValueError(f"active_campaign '{active}' not found in campaigns")
        cfg["campaign"] = {**(cfg.get("campaign") or {}), **campaigns[active], "id": active}
    campaign = cfg.get("campaign") or {}
    CAMPAIGN_CFG = campaign
    TRACKING_TABLE = (campaign.get("tracking_table") or "email_sent").strip()
    AUDIENCE_TABLE = (campaign.get("audience_table") or "").strip()
    SOURCE_TABLE = (campaign.get("source_table") or "").strip()
    SOURCE_CSV = (campaign.get("source_csv") or "").strip()
    tags = campaign.get("source_role_tags") or []
    SOURCE_ROLE_TAGS = tuple(str(t).strip() for t in tags if str(t).strip())
    return cfg


def resolve_source_csv(cfg, override=None):
    raw = (override or SOURCE_CSV or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_DIR / path
    return path


def resolve_db_path(cfg):
    db = ((cfg.get("database") or {}).get("path") or "").strip()
    if not db:
        raise ValueError("Set database.path in mail_config.json")
    return Path(db)


def init_tracking_db(conn):
    cursor = conn.cursor()
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {TRACKING_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            company_name TEXT,
            from_profile TEXT,
            subject TEXT,
            status TEXT,
            error_message TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            message_id TEXT,
            entity_key TEXT
        )
    """)
    cols = {r[1] for r in cursor.execute(f"PRAGMA table_info({TRACKING_TABLE})")}
    if "entity_key" not in cols:
        cursor.execute(f"ALTER TABLE {TRACKING_TABLE} ADD COLUMN entity_key TEXT")
    cursor.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TRACKING_TABLE}_entity ON {TRACKING_TABLE}(entity_key)"
    )
    conn.commit()


def clean_email(raw_email):
    if not raw_email:
        return ""
    unquoted = str(raw_email).strip()
    for _ in range(3):
        decoded = urllib.parse.unquote(unquoted)
        if decoded == unquoted:
            break
        unquoted = decoded
    unquoted = unquoted.strip().lower()
    unquoted = re.sub(r"^(?:u003[ce]|3[ce]|%3[ce])+", "", unquoted)
    if unquoted in {"none_found", "none", "n/a", "na", "null", "nil"}:
        return ""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", unquoted)
    if not match:
        return ""
    email = match.group(0)
    local_part, _, domain = email.partition("@")
    if not domain:
        return ""
    if any(token in domain for token in BLOCKED_DOMAIN_SUBSTRINGS):
        return ""
    if re.fullmatch(r"[0-9a-f]{20,}", local_part):
        return ""
    for kw in SKIP_LOCAL_PARTS:
        if kw in local_part:
            return ""
    if len(email) > 80 or len(local_part) > 60:
        return ""
    return email


def _preference_score(email, designation=""):
    local = (email.split("@")[0] if email else "").lower()
    des = (designation or "").lower()
    score = 0
    for i, kw in enumerate(PREFERRED_LOCAL_PARTS):
        if kw in local or kw in des:
            score = max(score, 100 - i)
    return score



def _table_exists(conn, table):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return bool(row)


def _load_flat_college_candidates(conn, already_sent_emails, already_sent_colleges, run_limit):
    """Load from flat college tables used by BD/ID/PK/LK style DBs."""
    # Prefer India faculty schema when present.
    if _table_exists(conn, "faculty_emails") and _table_exists(conn, "colleges"):
        return None

    flat_tables = (
        "colleges_bangladesh",
        "colleges_indonesia",
        "colleges_pakistan",
        "colleges_sri_lanka",
        "colleges",
    )
    table = None
    for t in flat_tables:
        if not _table_exists(conn, t):
            continue
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({t})")}
        if {"id", "name", "email"}.issubset(cols):
            table = t
            break
    if not table:
        return None

    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    website_expr = "website" if "website" in cols else "'' AS website"
    rows = conn.execute(
        f"""
        SELECT id AS college_id, name AS college_name, email AS email, {website_expr}
        FROM {table}
        WHERE email IS NOT NULL AND TRIM(email) != ''
        ORDER BY id ASC
        """
    )
    candidates = []
    seen = set()
    for r in rows:
        entity_key = str(r["college_id"])
        if entity_key in already_sent_colleges:
            continue
        email = clean_email(r["email"])
        if not email or email in already_sent_emails or email in seen:
            continue
        seen.add(email)
        website = ""
        try:
            website = r["website"] or ""
        except Exception:
            website = ""
        candidates.append({
            "email": email,
            "company_name": (r["college_name"] or "").strip() or "your college",
            "entity_key": entity_key,
            "website": website,
        })
        if len(candidates) >= max(1, int(run_limit)):
            break
    return candidates


def _is_gmail(email):
    return (email or "").lower().endswith(("@gmail.com", "@googlemail.com"))


def get_college_candidates(db_path, run_limit, gmail_only=False, extra_blocked=None,
                           max_email_college_count=8):
    """Load unsent college contacts.

    India (colleges + faculty_emails): every cleaned faculty email is eligible
    (multiple emails per college are all sent). Other country flat tables stay
    one-email-per-college. gmail_only=True keeps only Gmail addresses.
    source_table=student_body_emails reads Student Council / Union / E-Cell / etc.
    One candidate per distinct email. Addresses that appear on many colleges
    (scraping junk) are skipped when max_email_college_count > 0.
    """
    conn = _connect_db(db_path)
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    already_sent_emails = {
        r[0]
        for r in cursor.execute(
            f"SELECT LOWER(TRIM(email)) FROM {TRACKING_TABLE} "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    already_sent_colleges = {
        r[0]
        for r in cursor.execute(
            f"SELECT TRIM(entity_key) FROM {TRACKING_TABLE} "
            "WHERE status = 'sent' AND entity_key IS NOT NULL AND TRIM(entity_key) != ''"
        )
    }

    # 2026-12-18: exclude_tables = earlier campaigns whose recipients must not get this one (same contest, e.g.
    # campaign_8 skips everyone campaign_7 already reached). Missing tables are ignored.
    for _t in (CAMPAIGN_CFG.get("exclude_tables") or []):
        try:
            _ex = {r[0] for r in cursor.execute(
                f"SELECT LOWER(TRIM(email)) FROM {_t} WHERE status = 'sent' AND email IS NOT NULL")}
            already_sent_emails |= _ex
            _exk = {r[0] for r in cursor.execute(
                f"SELECT TRIM(entity_key) FROM {_t} WHERE status = 'sent' AND entity_key IS NOT NULL AND TRIM(entity_key) != ''")}
            already_sent_colleges |= _exk
            print(f"[Exclude] {_t}: {len(_ex)} addresses / {len(_exk)} colleges already reached - skipped")
        except sqlite3.Error as _e:
            print(f"[Exclude] {_t}: not used ({_e})")

    # Central college block list (all countries, every rerun)
    college_blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(college_blocked)} addresses (all college campaigns)")
    already_sent_emails |= college_blocked
    if extra_blocked:
        already_sent_emails |= {e.strip().lower() for e in extra_blocked if e}
    bounced = load_bounce_and_unsubscribe_set()
    print(f"[Do-not-email] Hard bounces + unsubscribes: {len(bounced)} addresses (Elastic)")
    already_sent_emails |= bounced

    district_codes = None
    if DISTRICTS:
        marks = ",".join("?" * len(DISTRICTS))
        district_codes = {
            r[0] for r in cursor.execute(
                f"SELECT aishe_code FROM colleges WHERE LOWER(TRIM(district)) IN ({marks})", DISTRICTS
            )
        }
        print(f"[Districts]    : {', '.join(DISTRICTS)} -> {len(district_codes)} colleges")

    if SOURCE_TABLE:
        if not _table_exists(conn, SOURCE_TABLE):
            conn.close()
            raise ValueError(f"source_table '{SOURCE_TABLE}' not found in {db_path}")
        role_filter = ""
        role_params: list = []
        if SOURCE_ROLE_TAGS:
            role_filter = f" AND role_tag IN ({','.join('?' * len(SOURCE_ROLE_TAGS))})"
            role_params = list(SOURCE_ROLE_TAGS)
            print(f"[Source]       : {SOURCE_TABLE} roles={', '.join(SOURCE_ROLE_TAGS)}")
        else:
            print(f"[Source]       : {SOURCE_TABLE} (all roles)")
        junk_emails = set()
        if max_email_college_count and max_email_college_count > 0:
            junk_emails = {
                (r[0] or "").strip().lower()
                for r in cursor.execute(
                    f"""
                    SELECT LOWER(TRIM(email))
                    FROM {SOURCE_TABLE}
                    WHERE email IS NOT NULL AND TRIM(email) != ''
                    GROUP BY LOWER(TRIM(email))
                    HAVING COUNT(DISTINCT aishe_code) > ?
                    """,
                    (int(max_email_college_count),),
                )
                if (r[0] or "").strip()
            }
            if junk_emails:
                print(
                    f"[Dedupe]       : skip {len(junk_emails)} emails appearing on "
                    f">{max_email_college_count} colleges"
                )
        rows = cursor.execute(
            f"""
            SELECT e.id AS row_id, e.aishe_code, e.college_name, e.email, e.role_tag
            FROM {SOURCE_TABLE} e
            WHERE e.email IS NOT NULL AND TRIM(e.email) != ''{role_filter}
            ORDER BY e.id ASC
            """,
            role_params,
        )
        candidates, seen_emails = [], set()
        for r in rows:
            aishe = (r["aishe_code"] or "").strip()
            if district_codes is not None and aishe not in district_codes:
                continue
            email = clean_email(r["email"])
            if not email or email in already_sent_emails or email in seen_emails:
                continue
            if email in junk_emails:
                continue
            if gmail_only and not _is_gmail(email):
                continue
            entity_key = f"{aishe}:sb:{r['row_id']}"
            if entity_key in already_sent_colleges:
                continue
            # One send per distinct email address (first college/role wins).
            seen_emails.add(email)
            candidates.append({
                "email": email,
                "company_name": (r["college_name"] or "").strip() or "your college",
                "entity_key": entity_key,
                "website": "",
            })
            if len(candidates) >= max(1, int(run_limit)):
                break
        conn.close()
        return candidates

    if AUDIENCE_TABLE:
        # Follow-up campaign: everyone successfully sent in the earlier campaign.
        audience_cols = {r[1] for r in cursor.execute(f"PRAGMA table_info({AUDIENCE_TABLE})")}
        no_hard_bounce = (
            " AND (bounce IS NULL OR bounce NOT LIKE 'hard:%')" if "bounce" in audience_cols else ""
        )
        rows = cursor.execute(
            f"SELECT LOWER(TRIM(email)) AS email, company_name, entity_key FROM {AUDIENCE_TABLE} "
            f"WHERE status = 'sent' AND email IS NOT NULL{no_hard_bounce} ORDER BY id ASC"
        )
        candidates, seen_emails = [], set()
        for r in rows:
            email = r["email"]
            if not email or email in already_sent_emails or email in seen_emails:
                continue
            if gmail_only and not _is_gmail(email):
                continue
            if district_codes is not None and (r["entity_key"] or "").split(":", 1)[0] not in district_codes:
                continue
            seen_emails.add(email)
            candidates.append({
                "email": email,
                "company_name": (r["company_name"] or "").strip() or "your college",
                "entity_key": r["entity_key"] or "",
                "website": "",
            })
            if len(candidates) >= max(1, int(run_limit)):
                break
        conn.close()
        return candidates

    flat = _load_flat_college_candidates(
        conn, already_sent_emails, already_sent_colleges, run_limit
    )
    if flat is not None:
        conn.close()
        return [c for c in flat if _is_gmail(c["email"])] if gmail_only else flat

    # India-style: colleges + faculty_emails — send ALL faculty emails per college.
    rows = cursor.execute(
        """
        SELECT c.aishe_code AS aishe_code,
               c.name AS college_name,
               f.email AS email,
               f.designation AS designation,
               f.id AS faculty_id
        FROM colleges c
        JOIN faculty_emails f ON f.aishe_code = c.aishe_code
        WHERE f.email IS NOT NULL AND TRIM(f.email) != ''
        ORDER BY c.aishe_code ASC, f.id ASC
        """
    )

    candidates = []
    seen_emails = set()
    for r in rows:
        aishe = (r["aishe_code"] or "").strip()
        if not aishe or (district_codes is not None and aishe not in district_codes):
            continue
        email = clean_email(r["email"])
        if not email or email in already_sent_emails or email in seen_emails:
            continue
        if gmail_only and not _is_gmail(email):
            continue
        faculty_id = r["faculty_id"]
        entity_key = f"{aishe}:{faculty_id}"
        # Skip only this contact if already successfully sent (not the whole college).
        if entity_key in already_sent_colleges:
            continue
        # Legacy one-per-college sends used entity_key=aishe only — still skip
        # that exact key, but do not block other faculty at the same college.
        seen_emails.add(email)
        candidates.append({
            "email": email,
            "company_name": (r["college_name"] or "").strip() or "your college",
            "entity_key": entity_key,
            "website": "",
        })
        if len(candidates) >= max(1, int(run_limit)):
            break

    conn.close()
    return candidates


def _record_sent_status_sqlite(db_path, email, company_name, from_profile, subject, status,
                               error_message=None, message_id=None, entity_key=None,
                               soft_fail=True):
    """Write one tracking row. soft_fail=True: never block the send loop on DB lock."""
    last_err = None
    attempts = 3 if soft_fail else 6
    for attempt in range(1, attempts + 1):
        conn = None
        try:
            conn = _connect_db(db_path, timeout_s=SQLITE_TRACK_TIMEOUT_S)
            init_tracking_db(conn)
            cursor = conn.cursor()
            cursor.execute(f"""
                INSERT OR REPLACE INTO {TRACKING_TABLE}
                    (email, company_name, from_profile, subject, status, error_message, message_id, entity_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (email, company_name, from_profile, subject, status, error_message, message_id, entity_key))
            conn.commit()
            return True
        except sqlite3.OperationalError as e:
            last_err = e
            if "locked" not in str(e).lower():
                if soft_fail:
                    print(f"[Track] WARN {email}: {e}")
                    return False
                raise
            time.sleep(min(0.5 * attempt, 2))
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
    if soft_fail:
        print(
            f"[Track] WARN DB locked — status not saved for {email} "
            f"({status}); send continues. last={last_err}"
        )
        return False
    if last_err:
        raise last_err
    return False


def record_sent_status(db_path, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None,
                       source_csv=None, csv_store=None):
    # Prefer SQLite tracking; if scrape holds the DB lock, soft-fail and keep sending.
    if db_path:
        _record_sent_status_sqlite(
            db_path, email, company_name, from_profile, subject, status,
            error_message=error_message, message_id=message_id, entity_key=entity_key,
            soft_fail=True,
        )
    if source_csv or csv_store is not None:
        update_csv_status(
            Path(source_csv) if source_csv else Path("."),
            entity_key or "",
            email,
            status,
            subject=subject or "",
            error_message=error_message or "",
            message_id=message_id or "",
            from_profile=from_profile or "",
            store=csv_store,
        )


def load_already_sent_emails(db_path, csv_path=None):
    """Union of campaign tracking (SQLite + optional CSV) — keyed by lowercased email."""
    sent = set()
    if db_path and Path(db_path).exists():
        try:
            conn = _connect_db(db_path)
            init_tracking_db(conn)
            sent |= {
                (r[0] or "").strip().lower()
                for r in conn.execute(
                    f"SELECT LOWER(TRIM(email)) FROM {TRACKING_TABLE} "
                    "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
                )
                if (r[0] or "").strip()
            }
            conn.close()
        except sqlite3.OperationalError:
            pass
    if csv_path and Path(csv_path).is_file():
        from student_body_csv import load_csv_rows
        for row in load_csv_rows(Path(csv_path)):
            status = (row.get("status") or "").strip().lower()
            if status in {"sent", "invalid"}:
                email = (row.get("email") or "").strip().lower()
                if email:
                    sent.add(email)
    return sent


def junk_emails_from_csv(csv_path, max_email_college_count=8):
    """Emails that appear under many distinct colleges in the CSV (scrape junk)."""
    if not max_email_college_count or max_email_college_count <= 0:
        return set()
    from student_body_csv import load_csv_rows
    by_email = {}
    for row in load_csv_rows(Path(csv_path)):
        email = (row.get("email") or "").strip().lower()
        if not email:
            continue
        aishe = (row.get("aishe_code") or "").strip() or (row.get("college_name") or "").strip()
        by_email.setdefault(email, set()).add(aishe)
    return {
        email for email, colleges in by_email.items()
        if len(colleges) > int(max_email_college_count)
    }


def dedupe_candidates_for_send(candidates, already_sent_emails=None, junk_emails=None):
    """Always run before send: one row per email; drop already-sent and junk."""
    already = {e.strip().lower() for e in (already_sent_emails or set()) if e}
    junk = {e.strip().lower() for e in (junk_emails or set()) if e}
    out = []
    seen = set()
    skipped_dup = 0
    skipped_sent = 0
    skipped_junk = 0
    for c in candidates:
        email = (c.get("email") or "").strip().lower()
        if not email:
            continue
        if email in already:
            skipped_sent += 1
            continue
        if email in junk:
            skipped_junk += 1
            continue
        if email in seen:
            skipped_dup += 1
            continue
        seen.add(email)
        out.append(c)
    return out, {
        "kept": len(out),
        "skipped_already_sent": skipped_sent,
        "skipped_duplicate": skipped_dup,
        "skipped_junk": skipped_junk,
        "input": len(candidates),
    }


def run_dedupe_before_send(candidates, db_path, csv_path=None, max_email_college_count=8):
    """Mandatory first step of every send: load tracking + collapse duplicates."""
    print("[Dedupe] Running before send...")
    already_sent = load_already_sent_emails(db_path, csv_path)
    junk = set()
    if csv_path and Path(csv_path).is_file():
        junk = junk_emails_from_csv(csv_path, max_email_college_count=max_email_college_count)
    deduped, stats = dedupe_candidates_for_send(
        candidates, already_sent_emails=already_sent, junk_emails=junk,
    )
    print(
        f"[Dedupe] Already sent/invalid: {len(already_sent)} | "
        f"junk (>{max_email_college_count} colleges): {len(junk)}"
    )
    print(
        f"[Dedupe] Pool {stats['input']} -> {stats['kept']} unique "
        f"(dropped {stats['skipped_already_sent']} already-sent, "
        f"{stats['skipped_duplicate']} duplicate rows, "
        f"{stats['skipped_junk']} junk)"
    )
    return deduped, already_sent


def load_template(cfg, project_dir):
    campaign = cfg.get("campaign") or {}
    rel = (campaign.get("template_html") or "templates/email_draft.html").strip()
    path = Path(rel)
    if not path.is_absolute():
        path = project_dir / path
    if not path.exists():
        raise FileNotFoundError(f"Email template not found: {path}")
    return path.read_text(encoding="utf-8")


def load_rate_limits(cfg):
    raw = cfg.get("rate_limits") or {}
    # Use defaults only when the key is missing — not when set to [] / [0, 0].
    if "between_emails_seconds" in raw:
        between = raw.get("between_emails_seconds")
    else:
        between = DEFAULT_RATE_LIMITS["between_emails_seconds"]
    if between is None:
        between = DEFAULT_RATE_LIMITS["between_emails_seconds"]
    if isinstance(between, (int, float)):
        between = [int(between), int(between)]
    lo, hi = int(between[0]), int(between[-1])
    if lo > hi:
        lo, hi = hi, lo

    if "milestones" in raw:
        milestone_items = raw.get("milestones") or []
    else:
        milestone_items = DEFAULT_RATE_LIMITS["milestones"]
    milestones = []
    for item in milestone_items:
        every = int(item.get("every") or 0)
        if every <= 0:
            continue
        pause = item.get("pause_seconds") or [0, 0]
        if isinstance(pause, (int, float)):
            pause = [int(pause), int(pause)]
        p_lo, p_hi = int(pause[0]), int(pause[-1])
        if p_lo > p_hi:
            p_lo, p_hi = p_hi, p_lo
        milestones.append({"every": every, "pause_seconds": [p_lo, p_hi]})
    milestones.sort(key=lambda m: m["every"])
    return {
        "between_emails_seconds": [max(0, lo), max(0, hi)],
        "milestones": milestones,
    }


def pick_seconds(bounds):
    lo, hi = int(bounds[0]), int(bounds[-1])
    if lo > hi:
        lo, hi = hi, lo
    if hi <= 0:
        return 0
    return random.randint(max(0, lo), hi)


def milestone_pause_after(count_done, milestones):
    if count_done <= 0 or not milestones:
        return None
    matched = [m for m in milestones if count_done % m["every"] == 0]
    if not matched:
        return None
    best = max(matched, key=lambda m: m["every"])
    return best["every"], best["pause_seconds"]


def shorten_college_for_subject(college_name, max_len=36):
    """Keep subject preview readable — long AISHE names otherwise eat the inbox line.

    Truncate without appending an ellipsis (`…` / `...`).
    """
    name = re.sub(r"\s+", " ", (college_name or "").strip()) or "your college"
    if len(name) <= max_len:
        return name
    cut = name[:max_len].rsplit(" ", 1)[0].strip(" ,;-")
    if len(cut) < max(12, max_len // 2):
        cut = name[:max_len].rstrip(" ,;-")
    return cut


def apply_placeholders(text, college_name="", calendar_link="", *, for_subject=False):
    name = (college_name or "").strip() or "your college"
    if for_subject:
        name = shorten_college_for_subject(name)
    cal = (calendar_link or "").strip() or "#"
    return (
        text.replace("{{college_name}}", name)
        .replace("[College Name]", name)
        .replace("{College}", name)
        .replace("{{company_name}}", name)
        .replace("{{calendar_link}}", cal)
        .replace("[Calendar Link]", cal)
    )


def _attachment_parts(paths):
    """2026-12-16: campaign "attachments" (e.g. the GPT GURU poster) -> [(name, mime, bytes)]."""
    import mimetypes
    out = []
    for p in paths or []:
        p = os.path.expanduser(p)
        with open(p, "rb") as f:
            out.append((os.path.basename(p), mimetypes.guess_type(p)[0] or "application/octet-stream", f.read()))
    return out


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 bcc_email=None, reply_to=None, attachments=None):
    headers = {
        "X-ElasticEmail-ApiKey": api_key,
        "Content-Type": "application/json",
    }
    recipients = {"To": [to_email]}
    if bcc_email:
        recipients["BCC"] = [bcc_email]
    content = {
        "Body": [{"ContentType": "HTML", "Content": html_body, "Charset": "utf-8"}],
        "From": f"{sender_name} <{sender_email}>",
        "Subject": subject,
    }
    if reply_to:
        content["ReplyTo"] = reply_to
    if attachments:
        import base64
        content["Attachments"] = [{"BinaryContent": base64.b64encode(data).decode("ascii"), "Name": name,
                                   "ContentType": mime} for name, mime, data in _attachment_parts(attachments)]
    resp = requests.post(
        ELASTIC_API_URL,
        headers=headers,
        json={"Recipients": recipients, "Content": content},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
    try:
        data = resp.json()
    except Exception:
        return resp.text or "ok"
    if isinstance(data, dict):
        return (
            data.get("TransactionID")
            or data.get("MessageID")
            or data.get("messageId")
            or str(data)
        )
    return str(data)


def send_via_smtp(smtp_cfg, sender_email, sender_name, to_email, subject, html_body,
                  bcc_email=None, reply_to=None, attachments=None):
    host = smtp_cfg.get("host") or "smtp.elasticemail.com"
    port = int(smtp_cfg.get("port") or 2525)
    login = (smtp_cfg.get("login") or "").strip()
    password = (smtp_cfg.get("password") or "").strip()
    use_tls = bool(smtp_cfg.get("use_tls", True))
    if not login or not password or password.startswith("YOUR_"):
        raise ValueError("Set smtp.login and smtp.password in mail_config.json")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = to_email
    if reply_to:
        msg["Reply-To"] = reply_to
    if bcc_email:
        msg["Bcc"] = bcc_email
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    for name, mime, data in _attachment_parts(attachments):
        from email.mime.base import MIMEBase
        from email import encoders
        part = MIMEBase(*mime.split("/", 1))
        part.set_payload(data)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=name)
        msg.attach(part)

    recipients = [to_email]
    if bcc_email:
        recipients.append(bcc_email)

    with smtplib.SMTP(host, port, timeout=60) as server:
        if use_tls:
            server.starttls()
        server.login(login, password)
        server.sendmail(sender_email, recipients, msg.as_string())
    return f"smtp:{to_email}"


def validate_credentials(cfg):
    ee = cfg.get("elasticemail") or {}
    api_key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or ee.get("api_key") or "").strip()
    sender = ee.get("sender") or {}
    sender_email = (sender.get("email") or "").strip()
    campaign = cfg.get("campaign") or {}
    sender_name = (campaign.get("sender_name") or sender.get("name") or "Sandeep Jain").strip()
    reply_to = (campaign.get("reply_to") or sender.get("reply_to") or "").strip() or None
    send_method = (cfg.get("send_method") or "api").strip().lower()
    smtp_cfg = cfg.get("smtp") or {}

    if not sender_email or sender_email.endswith("yourverifieddomain.com"):
        raise ValueError("Set elasticemail.sender.email in mail_config.json to a verified sender.")
    if send_method == "api":
        if not api_key or api_key.startswith("YOUR_"):
            raise ValueError("Set elasticemail.api_key in mail_config.json")
    elif send_method == "smtp":
        password = (smtp_cfg.get("password") or "").strip()
        login = (smtp_cfg.get("login") or "").strip()
        if not login or not password or password.startswith("YOUR_"):
            raise ValueError("Set smtp.login and smtp.password in mail_config.json")
    else:
        raise ValueError("send_method must be 'api' or 'smtp'")

    return {
        "api_key": api_key,
        "sender_email": sender_email,
        "sender_name": sender_name,
        "reply_to": reply_to,
        "send_method": send_method,
        "smtp": smtp_cfg,
        "attachments": list(campaign.get("attachments") or []),
    }


def send_one(transport, to_email, subject, html_body, bcc_email=None):
    if transport["send_method"] == "smtp":
        return send_via_smtp(
            transport["smtp"], transport["sender_email"], transport["sender_name"],
            to_email, subject, html_body, bcc_email=bcc_email,
            reply_to=transport.get("reply_to"), attachments=transport.get("attachments"),
        )
    return send_via_api(
        transport["api_key"], transport["sender_email"], transport["sender_name"],
        to_email, subject, html_body, bcc_email=bcc_email,
        reply_to=transport.get("reply_to"), attachments=transport.get("attachments"),
    )


def send_college_emails(cfg, dry_run=False, limit=None, test_to=None, no_prompt=False,
                        gmail_no_verify=False, no_verify=False, source_csv=None,
                        subject_override=None, skip_bounce_sync=False):
    campaign = cfg.get("campaign") or {}
    skip_verify = gmail_no_verify or no_verify or bool(campaign.get("no_verify"))
    transport = validate_credentials(cfg)
    if skip_bounce_sync:
        print("[Bounces] Skipped (--skip-bounce-sync)")
    else:
        run_bounce_sync()
    db_path = resolve_db_path(cfg)
    csv_path = resolve_source_csv(cfg, override=source_csv)
    if csv_path:
        if not csv_path.is_file():
            raise FileNotFoundError(f"source_csv not found: {csv_path}")
    elif not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    campaign = cfg.get("campaign") or {}
    subject_template = (subject_override or campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json (or pass --subject)")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    calendar_link = (campaign.get("calendar_link") or "").strip()
    cycle_limit = int(limit or campaign.get("cycle_limit") or DEFAULT_BATCH_SIZE)
    campaign_label = (campaign.get("label") or "InternSafari Colleges").strip()
    template_html = load_template(cfg, PROJECT_DIR)

    # Verify chunk scales with send cap (batch of 50 should not verify 1000).
    # Oversample a bit so Invalid/Risky still leave enough Valid to hit cycle_limit.
    raw_verify = (campaign.get("verify_chunk") if campaign else None)
    try:
        verify_chunk = int(raw_verify) if raw_verify not in (None, "") else 0
    except (TypeError, ValueError):
        verify_chunk = 0
    if verify_chunk <= 0:
        verify_chunk = min(DEFAULT_VERIFY_CHUNK, max(50, cycle_limit * 3))
    pool_limit = max(cycle_limit * 3, cycle_limit + verify_chunk)
    csv_store = None
    # Tracking union (SQLite + CSV) loads first so candidate fetch never re-queues sent IDs.
    already_sent_preload = load_already_sent_emails(db_path, csv_path)
    if csv_path:
        college_blocked = refresh_and_load_college_block()
        bounced = load_bounce_and_unsubscribe_set()
        blocked = set(college_blocked) | set(bounced) | set(already_sent_preload)
        print(f"[Do-not-email] College block list: {len(college_blocked)} | bounces/unsub: {len(bounced)}")
        print(f"[Source CSV]   : {csv_path}")
        csv_store = CsvStatusStore(csv_path, flush_every=25)
        candidates = get_csv_candidates(
            csv_path, pool_limit, blocked,
            gmail_only=gmail_no_verify,
            clean_email=clean_email,
            is_gmail=_is_gmail,
        )
    else:
        candidates = get_college_candidates(
            db_path, pool_limit, gmail_only=gmail_no_verify,
            extra_blocked=already_sent_preload,
        )
    # Mandatory: dedupe always runs before any send / verify.
    candidates, already_sent_emails = run_dedupe_before_send(
        candidates, db_path, csv_path=csv_path,
    )
    session_sent_emails = set(already_sent_emails)
    rate_limits = load_rate_limits(cfg)
    print(
        f"[Rate limits] : between {rate_limits['between_emails_seconds']}s | "
        f"milestones {len(rate_limits['milestones'])}"
    )
    raw_min_score = campaign.get("gmail_unknown_min_score", 0.77)
    gmail_unknown_min_score = (
        float(raw_min_score) if raw_min_score not in (None, "") else None
    )

    print("=" * 70)
    print(f"=== {campaign_label} ===")
    print("=" * 70)
    if csv_path:
        src = f" | source_csv {csv_path.name}"
    else:
        src = f" | source {SOURCE_TABLE}" if SOURCE_TABLE else ""
    aud = f" | audience: sent in {AUDIENCE_TABLE}" if AUDIENCE_TABLE else ""
    track_label = f"{TRACKING_TABLE}" + (f"+CSV" if csv_path else "")
    print(f"[Campaign]     : {campaign.get('id') or 'campaign'} | template {campaign.get('template_html')} "
          f"| tracking {track_label}{src}{aud}")
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Database]    : {db_path}" + (" | CSV status also updated" if csv_path else ""))
    if gmail_no_verify:
        print(f"[Mode]        : GMAIL ONLY, no verification; cycle cap {cycle_limit}")
    elif skip_verify:
        print(f"[Mode]        : ALL DOMAINS, no verification; cycle cap {cycle_limit}")
    else:
        print(f"[Mode]        : verify {verify_chunk} then send; cycle cap {cycle_limit}")
        if gmail_unknown_min_score is None:
            print("[Gmail rule]  : off (Valid only)")
        elif gmail_unknown_min_score <= 0:
            print("[Gmail rule]  : send all Gmail Unknown (Invalid/Risky still skipped)")
        else:
            print(f"[Gmail rule]  : send Gmail Unknown if score >= {gmail_unknown_min_score}")
    print(f"[Candidates]  : {len(candidates)} pooled (send up to {cycle_limit})")
    print("=" * 70)

    if test_to:
        if not candidates:
            print("[Status] No unsent college candidates available.")
            return
        sample = candidates[0]
        subject = apply_placeholders(
            subject_template, sample["company_name"], calendar_link, for_subject=True,
        )
        body = apply_placeholders(template_html, sample["company_name"], calendar_link)
        print(f"\n[TEST SEND] college={sample['company_name']} -> {test_to}")
        try:
            msg_id = send_one(transport, test_to.strip(), subject, body)
            print(f"  [OK] id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        return

    if dry_run:
        subject = apply_placeholders(
            subject_template, "Test College", calendar_link, for_subject=True,
        )
        body = apply_placeholders(template_html, "Test College", calendar_link)
        test_email = "sandeepjain200019@gmail.com"
        try:
            msg_id = send_one(transport, test_email, subject, body, bcc_email=monitor_email)
            print(f"[DRY RUN] Sent to {test_email}. id={msg_id}")
        except Exception as e:
            print(f"[DRY RUN] Failed: {e}")
        return

    if not candidates:
        print("[Status] No unsent college emails remaining.")
        return

    if not no_prompt:
        print(
            f"\nPress ENTER to verify-then-send up to {cycle_limit} college emails "
            f"(chunks of {verify_chunk})..."
        )
        print("Or type 'c' and press Enter to cancel...")
        try:
            if input().strip().lower() == "c":
                print("Cancelled by user.")
                return
        except (EOFError, KeyboardInterrupt):
            pass
    else:
        print(f"\n[{time.strftime('%H:%M:%S')}] Starting verify-then-send college batch (no prompt)...")

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            f"Started: {campaign_label}",
            f"Sending up to {cycle_limit} | tracking {TRACKING_TABLE}",
            tags="hourglass_flowing_sand",
        )

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0
    bcc_done = False   # 2026-12-17 user: exactly ONE BCC per run, on the first email actually sent
    log_path = start_cycle_log(keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === College Elastic Email | "
            f"sent {sent_in_cycle}/{cycle_limit} | failed {failed_in_cycle} | "
            f"invalid {invalid_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    try:
        if gmail_no_verify:
            flow = "Gmail only, no verification"
        elif skip_verify:
            flow = "All domains, no verification"
        else:
            flow = f"Verify {verify_chunk} -> send Valid"
        console.writeln(
            f"[Cycle] {flow}, until {cycle_limit} sent. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        offset = 0
        chunk_num = 0
        while sent_in_cycle < cycle_limit:
            if offset >= len(candidates):
                if csv_path:
                    # CSV campaigns must not refill from SQLite — that re-sends
                    # addresses already marked sent in the snapshot.
                    console.writeln(
                        "[Status] CSV candidate pool exhausted "
                        f"(sent {sent_in_cycle} this run). Re-export to add new rows."
                    )
                    break
                more = get_college_candidates(
                    db_path, max(verify_chunk * 3, verify_chunk),
                    gmail_only=gmail_no_verify,
                    extra_blocked=session_sent_emails,
                )
                more, _stats = dedupe_candidates_for_send(
                    more, already_sent_emails=session_sent_emails,
                )
                if not more:
                    console.writeln("[Status] No more college candidates available.")
                    break
                candidates = more
                offset = 0

            chunk = candidates[offset:offset + verify_chunk]
            offset += len(chunk)
            if not chunk:
                break
            chunk_num += 1
            # Drop any address already handled this run (or earlier tracking).
            chunk = [
                c for c in chunk
                if (c.get("email") or "").strip().lower() not in session_sent_emails
            ]
            if not chunk:
                continue
            if skip_verify:
                to_send = list(chunk)
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] "
                    f"{len(to_send)} {'Gmail' if gmail_no_verify else 'emails'} (no verification)"
                )
                chunk = []
            else:
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [Verify chunk {chunk_num}] "
                    f"{len(chunk)} emails..."
                )
                try:
                    verify_map = verify_emails_bulk(
                        transport["api_key"],
                        [c["email"] for c in chunk],
                        log_fn=console.writeln,
                    )
                except VerifyQuotaError as exc:
                    console.writeln(
                        f"[Stop] Elastic Email refused verification ({exc}). "
                        "No addresses were marked; upgrade the plan or retry later."
                    )
                    break
                to_send = []

            for candidate in chunk:
                email = candidate["email"]
                result = verify_map.get(email.lower(), "Unknown")
                if is_sendable_verify_result(result) or is_sendable_gmail_unknown(
                    email, result, gmail_unknown_min_score
                ):
                    to_send.append(candidate)
                else:
                    college_name = candidate["company_name"]
                    entity_key = candidate.get("entity_key") or ""
                    console.writeln(
                        f"  SKIP {college_name} | {email} | verify={result}"
                    )
                    record_sent_status(
                        db_path, email, college_name, transport["sender_email"],
                        "(not sent - failed verification)", "invalid",
                        f"verify:{result}", None, entity_key=entity_key,
                        source_csv=csv_path, csv_store=csv_store,
                    )
                    session_sent_emails.add(email.strip().lower())
                    invalid_in_cycle += 1

            if not skip_verify:
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] "
                    f"{len(to_send)} sendable of {len(chunk)}"
                )
            for candidate in to_send:
                if sent_in_cycle >= cycle_limit:
                    break
                email = candidate["email"]
                email_l = email.strip().lower()
                if email_l in session_sent_emails:
                    continue
                college_name = candidate["company_name"]
                entity_key = candidate.get("entity_key") or ""
                subject = apply_placeholders(
                    subject_template, college_name, calendar_link, for_subject=True,
                )
                body = apply_placeholders(template_html, college_name, calendar_link)
                send_attempts += 1
                should_bcc = bool(monitor_email and not bcc_done)
                bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] "
                    f"[{sent_in_cycle + 1}/{cycle_limit}] "
                    f"{college_name} -> {email}{bcc_tag}"
                )
                try:
                    msg_id = send_one(
                        transport, email, subject, body,
                        bcc_email=monitor_email if should_bcc else None,
                    )
                    if should_bcc:
                        bcc_done = True               # copy delivered with this send: no more BCC this run
                    console.writeln(f"  OK  {college_name} | {email} | id={msg_id}")
                    record_sent_status(
                        db_path, email, college_name, transport["sender_email"],
                        subject, "sent", None, str(msg_id), entity_key=entity_key,
                        source_csv=csv_path, csv_store=csv_store,
                    )
                    session_sent_emails.add(email_l)
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {college_name} | {email} | {e}")
                    record_sent_status(
                        db_path, email, college_name, transport["sender_email"],
                        subject, "failed", str(e), None, entity_key=entity_key,
                        source_csv=csv_path, csv_store=csv_store,
                    )
                    failed_in_cycle += 1

                milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
                if milestone and sent_in_cycle < cycle_limit:
                    every, pause_bounds = milestone
                    pause_s = pick_seconds(pause_bounds)
                    if pause_s > 0:
                        console.writeln(
                            f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                            f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                        )
                        time.sleep(pause_s)
                elif sent_in_cycle < cycle_limit:
                    gap = pick_seconds(rate_limits["between_emails_seconds"])
                    if gap > 0:
                        time.sleep(gap)

        console.writeln(
            f"[Finished] Sent {sent_in_cycle}, failed {failed_in_cycle}, "
            f"invalid/skipped {invalid_in_cycle}."
        )
    finally:
        if csv_store is not None:
            try:
                csv_store.flush()
            except Exception:
                pass
        cycle_log.close()

    print(
        f"\n[Finished] {campaign_label}: sent {sent_in_cycle}, failed {failed_in_cycle}, "
        f"invalid {invalid_in_cycle}."
    )
    print(f"[Log] {log_path}")
    print("[Next] Run the same command again for the next cycle.")
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            f"Finished: {campaign_label}",
            f"sent {sent_in_cycle}, failed {failed_in_cycle}, invalid {invalid_in_cycle}\nLog: {log_path}",
            tags="white_check_mark",
        )


def main():
    parser = argparse.ArgumentParser(description="Send InternSafari college emails (batch 100)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None)
    parser.add_argument("--limit", type=int, default=None, help="Override batch size (default 100)")
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument(
        "--gmail-no-verify",
        action="store_true",
        help="Send only to Gmail addresses, skipping Elastic verification",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Send to all unsent addresses (any domain), skipping Elastic verification",
    )
    parser.add_argument(
        "--districts",
        nargs="+",
        default=None,
        help='Only colleges in these districts, e.g. --districts Kolkata Howrah "North 24 Parganas"',
    )
    parser.add_argument(
        "--campaign",
        default=None,
        help="Override active_campaign for this run, e.g. --campaign campaign_1",
    )
    parser.add_argument(
        "--source-csv",
        default=None,
        help="Send/track against a CSV snapshot instead of writing faculty_emails.db",
    )
    parser.add_argument(
        "--subject",
        default=None,
        help="Override campaign subject for this run only (use {College} placeholder)",
    )
    parser.add_argument(
        "--skip-bounce-sync",
        action="store_true",
        help="Skip Elastic bounce sync at start/end (faster start if API hangs)",
    )
    args = parser.parse_args()

    global DISTRICTS
    DISTRICTS = [d.strip().lower() for d in (args.districts or []) if d.strip()]
    cfg, cfg_path = load_config(args.config, campaign=args.campaign)
    print(f"[Config] Loaded {cfg_path}", flush=True)
    send_college_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        gmail_no_verify=args.gmail_no_verify,
        no_verify=args.no_verify,
        source_csv=args.source_csv,
        subject_override=args.subject,
        skip_bounce_sync=args.skip_bounce_sync,
    )
    if not args.skip_bounce_sync:
        run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
