#!/usr/bin/env python3
"""Send US H1B sponsor outreach emails via Elastic Email (API or SMTP)."""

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
    is_sendable_verify_result,
    verify_emails_bulk,
)

# Shared never-mail list (responders) — common to US/UK/international campaigns
import sys as _sys
_ELASTICMAIL_ROOT = Path(__file__).resolve().parents[1]
if str(_ELASTICMAIL_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_ELASTICMAIL_ROOT))
from do_not_email import load_do_not_email_set, import_emails_from_file, DEFAULT_IMPORT_FILE, is_company_blocked
from sync_elastic_bounces import run_bounce_sync

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
CLAUDES_ROOT = Path("/Users/sandeepjain/Downloads/Claudes")

RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 4
CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
DEFAULT_SOFT_STOP_AFTER = 20000

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 4],
    "milestones": [
        {"every": 100, "pause_seconds": [15, 30]},
        {"every": 500, "pause_seconds": [45, 90]},
        {"every": 1000, "pause_seconds": [120, 180]},
    ],
}

ASSET_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".ico", ".tiff", ".tif",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".mp4", ".mp3",
    "@2x", "@3x", "@1x", ".resize",
)

GENERIC_ROLE_KEYWORDS = ()  # unused: role mailbox types kept; Elastic verify is the gate


def load_config(config_path=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your Elastic Email keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), path


def resolve_db_path(cfg):
    db = (cfg.get("database") or {}).get("path") or ""
    db = db.strip()
    if not db:
        raise ValueError("Set database.path in mail_config.json")
    return Path(db)


def init_tracking_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            company_name TEXT,
            from_profile TEXT,
            subject TEXT,
            status TEXT,
            error_message TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            message_id TEXT
        )
    """)
    conn.commit()


def clean_email(raw_email):
    """Normalize address; keep role/generic mailboxes (info@, sales@, etc.).

    Elastic Email verification decides sendability. Still drop asset-like
    false positives and absurdly long strings.
    """
    if is_company_blocked(raw_email):
        return ""
    if not raw_email:
        return ""
    unquoted = str(raw_email).strip()
    # Decode repeatedly for values like %257c → %7c → |
    for _ in range(3):
        decoded = urllib.parse.unquote(unquoted)
        if decoded == unquoted:
            break
        unquoted = decoded
    unquoted = unquoted.strip().lower()

    for ext in ASSET_EXTENSIONS:
        if ext in unquoted:
            return ""

    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", unquoted)
    if not match:
        return ""

    email = match.group(0)
    local_part = email.split("@")[0]

    if len(email) > 80 or len(local_part) > 60:
        return ""

    return email


GOVERNMENT_DOMAIN_SUFFIXES = (
    ".gov.uk", ".gov.scot", ".gov.wales", ".police.uk", ".nhs.uk", ".nhs.net",
    ".mod.uk", ".parliament.uk",
)


def is_government_contact(email, website):
    """True for UK public-sector inboxes / sites (no GCC buying decision there)."""
    domain = "." + (email or "").rsplit("@", 1)[-1].lower()
    site = "." + (urllib.parse.urlparse(website or "").hostname or "").lower()
    return any(domain.endswith(s) or site.endswith(s) for s in GOVERNMENT_DOMAIN_SUFFIXES)


def get_candidates(
    db_path,
    run_limit,
    sources=None,
    blocked_emails=None,
    created_since=None,
    skip_government=False,
):
    """Load unsent cleaned emails from configured DB sources.

    created_since: only rows whose created_at >= this date (tables without a
    created_at column are skipped). skip_government: drop public-sector inboxes.
    """
    default_sources = [
        {"table": "company_emails", "email": "email", "company": "company_name", "website": "website"},
        {"table": "h1b_employers", "email": "email", "company": "employer_name", "website": "website"},
    ]
    source_list = sources if sources else default_sources
    blocked = blocked_emails if blocked_emails is not None else set()

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    already_sent = set()
    for row in cursor.execute(
        "SELECT LOWER(TRIM(email)) FROM email_sent "
        "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
    ):
        already_sent.add(row[0])

    candidates = []
    seen = set()
    target = max(1, int(run_limit)) * 2
    skipped_do_not = 0
    skipped_government = 0

    for src in source_list:
        if len(candidates) >= target:
            break
        table = (src.get("table") or "").strip()
        email_col = (src.get("email") or "email").strip()
        company_col = (src.get("company") or "company_name").strip()
        website_col = (src.get("website") or "website").strip()
        if not table:
            continue
        # Confirm table exists
        exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        ).fetchone()
        if not exists:
            continue
        sql = (
            f"SELECT {email_col} AS email, {company_col} AS company_name, "
            f"{website_col} AS website FROM {table} "
            f"WHERE {email_col} IS NOT NULL AND TRIM({email_col}) != ''"
        )
        params = ()
        if created_since:
            cols = {r[1] for r in cursor.execute(f"PRAGMA table_info({table})")}
            if "created_at" not in cols:
                continue
            sql += " AND created_at >= ?"
            params = (created_since,)
        try:
            rows = cursor.execute(sql, params).fetchall()
        except sqlite3.Error:
            continue
        for r in rows:
            e = clean_email(r["email"])
            if not e or e in already_sent or e in seen:
                continue
            if e in blocked:
                skipped_do_not += 1
                continue
            if skip_government and is_government_contact(e, r["website"]):
                skipped_government += 1
                continue
            seen.add(e)
            candidates.append({
                "email": e,
                "company_name": r["company_name"] or "Your Company",
                "website": r["website"] or "",
            })
            if len(candidates) >= target:
                break

    conn.close()
    if skipped_do_not:
        print(f"[Do-not-email] Skipped {skipped_do_not} responder addresses from shared list")
    if skipped_government:
        print(f"[Filter] Skipped {skipped_government} government / public-sector addresses")
    return candidates


def count_remaining_unsent(db_path, sources=None, blocked_emails=None):
    """Count how many cleaned unsent emails remain (excluding do-not-email)."""
    # Load with a high cap to approximate remaining queue size
    return len(get_candidates(db_path, 100000, sources=sources, blocked_emails=blocked_emails))


def get_quota_failed_candidates(db_path, run_limit=None):
    """
    Load emails that failed due to Elastic Email plan/quota limit and were
    never successfully sent afterward.
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    already_sent = set()
    for row in cursor.execute(
        "SELECT LOWER(TRIM(email)) FROM email_sent "
        "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
    ):
        already_sent.add(row[0])

    rows = cursor.execute(
        """
        SELECT email, company_name, error_message, sent_at
        FROM email_sent
        WHERE status = 'failed'
          AND (
            LOWER(COALESCE(error_message, '')) LIKE '%plan limit%'
            OR LOWER(COALESCE(error_message, '')) LIKE '%no_emails_for_campaign%'
            OR LOWER(COALESCE(error_message, '')) LIKE '%above your plan%'
            OR LOWER(COALESCE(error_message, '')) LIKE '%quota%'
          )
        ORDER BY sent_at ASC, id ASC
        """
    )

    candidates = []
    seen = set()
    for r in rows:
        e = clean_email(r["email"])
        if not e or e in already_sent or e in seen:
            continue
        seen.add(e)
        candidates.append({
            "email": e,
            "company_name": r["company_name"] or "Your Company",
            "website": "",
        })
        if run_limit and len(candidates) >= int(run_limit):
            break

    conn.close()
    return candidates


def record_sent_status(db_path, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None):
    conn = sqlite3.connect(str(db_path))
    init_tracking_db(conn)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO email_sent
            (email, company_name, from_profile, subject, status, error_message, message_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message, message_id))
    conn.commit()
    conn.close()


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
    between = raw.get("between_emails_seconds") or DEFAULT_RATE_LIMITS["between_emails_seconds"]
    if isinstance(between, (int, float)):
        between = [int(between), int(between)]
    lo, hi = int(between[0]), int(between[-1])
    if lo > hi:
        lo, hi = hi, lo

    milestones = []
    for item in (raw.get("milestones") or DEFAULT_RATE_LIMITS["milestones"]):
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
    """
    After `count_done` emails, return (every, pause_bounds) for the longest
    matching milestone only (e.g. 1000 beats 500 beats 100).
    """
    if count_done <= 0 or not milestones:
        return None
    matched = [m for m in milestones if count_done % m["every"] == 0]
    if not matched:
        return None
    best = max(matched, key=lambda m: m["every"])
    return best["every"], best["pause_seconds"]


def estimate_send_seconds(n, rate_limits):
    if n <= 0:
        return 0
    between = rate_limits["between_emails_seconds"]
    avg_gap = (between[0] + between[1]) / 2.0
    api_overhead = 0.7
    total = n * api_overhead + max(0, n - 1) * avg_gap
    for m in rate_limits["milestones"]:
        every = m["every"]
        p = m["pause_seconds"]
        avg_p = (p[0] + p[1]) / 2.0
        # Count milestones where this every is the longest match
        larger = [x["every"] for x in rate_limits["milestones"] if x["every"] > every]
        hits = 0
        for k in range(every, n + 1, every):
            if any(k % big == 0 for big in larger):
                continue
            hits += 1
        total += hits * avg_p
    return total


def resolve_company_name(company_name=""):
    if company_name and company_name != "Your Company":
        return company_name
    return "your organization"


def apply_company_placeholders(text, company_name="", hq_country="US"):
    c_name = resolve_company_name(company_name)
    hq = (hq_country or "").strip() or "US"
    return (
        text.replace("{{hq_country}}", hq)
        .replace("{HQ country}", hq)
        .replace("{{company_name}}", c_name)
        .replace("{Company Name}", c_name)
        .replace("{Company}", c_name)
        .replace("{company}", c_name)
    )


def build_email_body(template_html, company_name="", hq_country="US"):
    return apply_company_placeholders(template_html, company_name, hq_country)


def build_subject(subject_template, company_name="", hq_country="US"):
    return apply_company_placeholders(subject_template, company_name, hq_country)


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 bcc_email=None, reply_to=None):
    headers = {
        "X-ElasticEmail-ApiKey": api_key,
        "Content-Type": "application/json",
    }
    recipients = {
        "To": [to_email],
    }
    if bcc_email:
        recipients["BCC"] = [bcc_email]

    content = {
        "Body": [
            {
                "ContentType": "HTML",
                "Content": html_body,
                "Charset": "utf-8",
            }
        ],
        "From": f"{sender_name} <{sender_email}>",
        "Subject": subject,
    }
    if reply_to:
        content["ReplyTo"] = reply_to

    payload = {
        "Recipients": recipients,
        "Content": content,
    }
    resp = requests.post(ELASTIC_API_URL, headers=headers, json=payload, timeout=60)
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
                  bcc_email=None, reply_to=None):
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
    sender_name = (sender.get("name") or "Sandeep Jain").strip()
    reply_to = (sender.get("reply_to") or "").strip() or None
    send_method = (cfg.get("send_method") or "api").strip().lower()
    smtp_cfg = cfg.get("smtp") or {}

    if not sender_email or sender_email.endswith("yourverifieddomain.com"):
        raise ValueError("Set elasticemail.sender.email in mail_config.json to a verified sender.")

    if send_method == "api":
        if not api_key or api_key.startswith("YOUR_"):
            raise ValueError(
                "Set elasticemail.api_key in mail_config.json (or ELASTIC_EMAIL_API_KEY env)."
            )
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
    }


def send_one(transport, to_email, subject, html_body, bcc_email=None):
    if transport["send_method"] == "smtp":
        return send_via_smtp(
            transport["smtp"],
            transport["sender_email"],
            transport["sender_name"],
            to_email,
            subject,
            html_body,
            bcc_email=bcc_email,
            reply_to=transport.get("reply_to"),
        )
    return send_via_api(
        transport["api_key"],
        transport["sender_email"],
        transport["sender_name"],
        to_email,
        subject,
        html_body,
        bcc_email=bcc_email,
        reply_to=transport.get("reply_to"),
    )


def send_h1b_emails(
    cfg,
    dry_run=False,
    limit=None,
    test_to=None,
    no_prompt=False,
    retry_quota_failed=False,
    no_verify=False,
    created_since=None,
    skip_government=False,
):
    transport = validate_credentials(cfg)
    db_path = resolve_db_path(cfg)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    cycle_limit = int(limit or campaign.get("cycle_limit") or 580)
    soft_stop_after = int(
        campaign.get("soft_stop_after")
        if campaign.get("soft_stop_after") is not None
        else DEFAULT_SOFT_STOP_AFTER
    )
    hq_country = (campaign.get("hq_country") or "US").strip() or "US"
    campaign_label = (campaign.get("label") or "Email Campaign").strip()
    template_html = load_template(cfg, PROJECT_DIR)
    db_sources = (cfg.get("database") or {}).get("sources")
    candidate_filters = {"created_since": created_since, "skip_government": skip_government}

    # Ensure responder list is loaded from gcc_mailer_emails.txt into shared table
    run_bounce_sync()
    try:
        import_stats = import_emails_from_file(DEFAULT_IMPORT_FILE)
        print(
            f"[Do-not-email] Shared table ready: {import_stats['total_in_table']} addresses "
            f"(+{import_stats['inserted']} new from gcc_mailer_emails.txt)"
        )
    except Exception as e:
        print(f"[Do-not-email] Warning: could not refresh import: {e}")
    blocked_emails = load_do_not_email_set()

    if retry_quota_failed:
        candidates = get_quota_failed_candidates(db_path, run_limit=max(cycle_limit * 3, cycle_limit))
        candidates = [c for c in candidates if c["email"] not in blocked_emails]
        mode_label = "RETRY quota-failed only (verify-then-send)"
    else:
        verify_chunk = int(campaign.get("verify_chunk") or DEFAULT_VERIFY_CHUNK)
        pool_limit = max(cycle_limit * 3, cycle_limit + verify_chunk)
        candidates = get_candidates(
            db_path, pool_limit, sources=db_sources, blocked_emails=blocked_emails,
            **candidate_filters,
        )
        mode_label = "verify-then-send (Valid only)"
    if no_verify:
        mode_label = "NO VERIFICATION - send all pre-filtered candidates"
    verify_chunk = int(campaign.get("verify_chunk") or DEFAULT_VERIFY_CHUNK)
    send_cap = cycle_limit
    if soft_stop_after > 0:
        send_cap = min(send_cap, soft_stop_after)
    rate_limits = load_rate_limits(cfg)
    est_secs = estimate_send_seconds(min(send_cap, len(candidates)), rate_limits)

    print("=" * 70)
    print(f"=== {campaign_label} Elastic Email Campaign ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    if transport.get("reply_to"):
        print(f"[Reply-To]    : {transport['reply_to']}")
    if transport["send_method"] == "smtp":
        smtp = transport["smtp"]
        print(f"[SMTP]        : {smtp.get('host')}:{smtp.get('port')}")
    print(f"[Database]    : {db_path}")
    print(f"[HQ country]  : {hq_country}")
    print(f"[Mode]        : {mode_label}")
    if not no_verify:
        print(f"[Verify]      : chunks of {verify_chunk}; send only Valid")
    if created_since or skip_government:
        print(
            f"[Filter]      : added since {created_since or 'any date'}"
            f"{'; skip government/public-sector' if skip_government else ''}"
        )
    print(f"[Do-not-email]: {len(blocked_emails)} blocked (shared across all campaigns)")
    print(f"[Candidates]  : {len(candidates)} pooled; send up to {send_cap}")
    if soft_stop_after > 0:
        print(f"[Soft stop]   : pause after {soft_stop_after} successful/attempted sends this run")
    print("[Template]    : fixed draft (no LLM customisation)")
    print(
        f"[Rate limits] : between emails "
        f"{rate_limits['between_emails_seconds'][0]}-{rate_limits['between_emails_seconds'][1]}s"
    )
    for m in rate_limits["milestones"]:
        print(
            f"                every {m['every']}: pause "
            f"{m['pause_seconds'][0]}-{m['pause_seconds'][1]}s"
        )
    print(f"[ETA]         : ~{est_secs / 3600:.1f} hours for this cycle (send cap)")
    print("=" * 70)

    if test_to:
        recipient = test_to.strip()
        if not candidates:
            print("[Status] No unsent candidates available to personalise the test email.")
            return
        sample = candidates[0]
        company_name = sample["company_name"]
        source_email = sample["email"]
        print("\n[TEST SEND] One email only — company personalisation from DB, recipient override.")
        print(f"  [DB company]  {company_name}")
        print(f"  [DB email]    {source_email} (NOT used as recipient; NOT marked sent)")
        print(f"  [Recipient]   {recipient}")
        subject = build_subject(subject_template, company_name, hq_country=hq_country)
        body = build_email_body(template_html, company_name, hq_country=hq_country)
        try:
            msg_id = send_one(transport, recipient, subject, body, bcc_email=None)
            print(f"  [OK] Sent test to {recipient}. id={msg_id}")
            print("  [DB] No email_sent update (company/email left unmarked).")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        print("[TEST SEND] Complete.\n")
        return

    if dry_run:
        print("\n[DRY RUN] Sending one test email only (no DB candidate updates)...")
        test_email = "sandeepjain200019@gmail.com"
        test_company = "Test Sponsor Corp"
        subject = build_subject(subject_template, test_company, hq_country=hq_country)
        body = build_email_body(template_html, test_company, hq_country=hq_country)
        try:
            msg_id = send_one(transport, test_email, subject, body, bcc_email=monitor_email)
            print(f"  [OK] Sent test to {test_email} (BCC {monitor_email}). id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        print("[DRY RUN] Complete.\n")
        return

    if not candidates:
        print("[Status] No unsent candidate emails remaining in the database.")
        return

    if transport["send_method"] != "api":
        raise ValueError("Email verification requires send_method 'api' (Elastic Email API key).")

    if not no_prompt:
        print(
            f"\nPress ENTER to verify-then-send up to {send_cap} emails "
            f"(chunks of {verify_chunk})..."
        )
        print("Or type 'c' and press Enter to cancel...")
        try:
            user_in = input()
            if user_in.strip().lower() == "c":
                print("Cancelled by user.")
                return
        except (EOFError, KeyboardInterrupt):
            pass
    else:
        print(f"\n[{time.strftime('%H:%M:%S')}] Starting verify-then-send cycle (no prompt)...")

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0

    log_path = start_cycle_log(keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)
    print(
        f"[Log] {log_path} "
        f"(clear to 0 every {CYCLE_LOG_MAX_LINES} lines; keep last {CYCLE_LOG_KEEP} cycle files)"
    )

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Elastic Email verify+send | "
            f"sent {sent_in_cycle}/{send_cap} | failed {failed_in_cycle} | "
            f"invalid {invalid_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    soft_stopped = False
    try:
        console.writeln(
            f"[Cycle] Verify {verify_chunk} -> send Valid, until {send_cap} sent. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        console.writeln(f"[Log file] {log_path}")

        offset = 0
        chunk_num = 0
        while sent_in_cycle < send_cap:
            if offset >= len(candidates):
                more = get_candidates(
                    db_path,
                    max(verify_chunk * 3, verify_chunk),
                    sources=db_sources,
                    blocked_emails=blocked_emails,
                    **candidate_filters,
                ) if not retry_quota_failed else []
                if retry_quota_failed:
                    more = [
                        c for c in get_quota_failed_candidates(
                            db_path, run_limit=max(verify_chunk * 3, verify_chunk)
                        )
                        if c["email"] not in blocked_emails
                    ]
                if not more:
                    console.writeln("[Status] No more candidates available.")
                    break
                candidates = more
                offset = 0

            chunk = candidates[offset:offset + verify_chunk]
            offset += len(chunk)
            if not chunk:
                break
            chunk_num += 1
            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] [Verify chunk {chunk_num}] "
                f"{len(chunk)} emails..."
            )
            if no_verify:
                verify_map = {c["email"].lower(): "Valid" for c in chunk}
            else:
                try:
                    verify_map = verify_emails_bulk(
                        transport["api_key"],
                        [c["email"] for c in chunk],
                        log_fn=console.writeln,
                    )
                except VerifyQuotaError as e:
                    console.writeln(
                        f"[Stop] Elastic verification blocked ({e}). Nothing marked; "
                        f"upgrade the plan or re-run with --no-verify."
                    )
                    break

            to_send = []
            for candidate in chunk:
                email = candidate["email"]
                result = verify_map.get(email.lower(), "Unknown")
                if is_sendable_verify_result(result):
                    to_send.append(candidate)
                else:
                    company_name = candidate["company_name"]
                    console.writeln(
                        f"  SKIP {company_name} | {email} | verify={result}"
                    )
                    record_sent_status(
                        db_path, email, company_name, transport["sender_email"],
                        "(not sent - failed verification)", "invalid",
                        f"verify:{result}", None,
                    )
                    invalid_in_cycle += 1

            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] "
                f"{len(to_send)} Valid of {len(chunk)}"
            )
            for candidate in to_send:
                if sent_in_cycle >= send_cap:
                    break
                email = candidate["email"]
                company_name = candidate["company_name"]
                subject = build_subject(subject_template, company_name, hq_country=hq_country)
                body = build_email_body(template_html, company_name, hq_country=hq_country)
                send_attempts += 1
                should_bcc = bool(monitor_email and send_attempts == 1)
                bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] "
                    f"[{sent_in_cycle + 1}/{send_cap}] "
                    f"{company_name} -> {email}{bcc_tag}"
                )
                try:
                    msg_id = send_one(
                        transport,
                        email,
                        subject,
                        body,
                        bcc_email=monitor_email if should_bcc else None,
                    )
                    console.writeln(f"  OK  {company_name} | {email} | id={msg_id}")
                    record_sent_status(
                        db_path, email, company_name, transport["sender_email"],
                        subject, "sent", None, str(msg_id),
                    )
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {company_name} | {email} | {e}")
                    record_sent_status(
                        db_path, email, company_name, transport["sender_email"],
                        subject, "failed", str(e), None,
                    )
                    failed_in_cycle += 1

                milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
                if milestone and sent_in_cycle < send_cap:
                    every, pause_bounds = milestone
                    pause_s = pick_seconds(pause_bounds)
                    if pause_s > 0:
                        console.writeln(
                            f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                            f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                        )
                        time.sleep(pause_s)
                elif sent_in_cycle < send_cap:
                    gap = pick_seconds(rate_limits["between_emails_seconds"])
                    if gap > 0:
                        time.sleep(gap)

                if soft_stop_after > 0 and sent_in_cycle >= soft_stop_after:
                    soft_stopped = True
                    console.writeln(
                        f"[SOFT STOP] Reached {sent_in_cycle} sent this run "
                        f"(cap {soft_stop_after})."
                    )
                    break

            if soft_stopped:
                break

        console.writeln(
            f"[Finished] Sent {sent_in_cycle}, failed {failed_in_cycle}, "
            f"invalid/skipped {invalid_in_cycle}."
        )
    finally:
        cycle_log.close()

    print(
        f"\n[Finished] {campaign_label} Elastic Email cycle complete. "
        f"Sent {sent_in_cycle}, failed {failed_in_cycle}, invalid {invalid_in_cycle}."
    )
    print(f"[Log] Saved: {log_path}")
    if soft_stopped:
        still_left = max(0, len(get_candidates(
            db_path, 100000, sources=db_sources, blocked_emails=blocked_emails,
            **candidate_filters,
        )))
        print("")
        print("=" * 70)
        print(" SOFT STOP — plan decision point")
        print("=" * 70)
        print(f" This run sent {sent_in_cycle} (soft_stop_after={soft_stop_after}).")
        print(f" Roughly {still_left} emails remain pending after verification filters.")
        if still_left > 0 and still_left < 10000:
            print(" Very few remain — decide whether to upgrade the Elastic Email plan.")
        elif still_left > 0:
            print(" Re-run the Full command after you decide on plan upgrade.")
        else:
            print(" No pending emails left after this stop.")
        print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Send outreach emails via Elastic Email")
    parser.add_argument("--dry-run", action="store_true", help="Send one test email only")
    parser.add_argument(
        "--test-to",
        default=None,
        help="Send one personalised test email to this address using next DB company; do not mark sent",
    )
    parser.add_argument("--limit", type=int, default=None, help="Override cycle send limit")
    parser.add_argument("--config", default=None, help="Path to mail_config.json")
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Start sending immediately (for double-click launcher)",
    )
    parser.add_argument(
        "--retry-quota-failed",
        action="store_true",
        help="Send only emails that previously failed due to plan/quota limits",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip Elastic verification (use while verify is blocked by plan limits)",
    )
    parser.add_argument(
        "--created-since",
        default=None,
        help="Only send to emails added on/after this date, e.g. 2026-09-28",
    )
    parser.add_argument(
        "--skip-government",
        action="store_true",
        help="Skip public-sector inboxes (.gov.uk, NHS, police, MOD, parliament)",
    )
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    send_h1b_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        retry_quota_failed=args.retry_quota_failed,
        no_verify=args.no_verify,
        created_since=args.created_since,
        skip_government=args.skip_government,
    )
    run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
