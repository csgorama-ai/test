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

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"

CONSOLE_MAX_LINES = 100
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


def load_config(config_path=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), path


def resolve_db_path(cfg):
    db = ((cfg.get("database") or {}).get("path") or "").strip()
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
            message_id TEXT,
            entity_key TEXT
        )
    """)
    cols = {r[1] for r in cursor.execute("PRAGMA table_info(email_sent)")}
    if "entity_key" not in cols:
        cursor.execute("ALTER TABLE email_sent ADD COLUMN entity_key TEXT")
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_email_sent_entity ON email_sent(entity_key)"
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


def get_college_candidates(db_path, run_limit, gmail_only=False):
    """Load unsent college contacts.

    India (colleges + faculty_emails): every cleaned faculty email is eligible
    (multiple emails per college are all sent). Other country flat tables stay
    one-email-per-college. gmail_only=True keeps only Gmail addresses.
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    already_sent_emails = {
        r[0]
        for r in cursor.execute(
            "SELECT LOWER(TRIM(email)) FROM email_sent "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    already_sent_colleges = {
        r[0]
        for r in cursor.execute(
            "SELECT TRIM(entity_key) FROM email_sent "
            "WHERE status = 'sent' AND entity_key IS NOT NULL AND TRIM(entity_key) != ''"
        )
    }

    # Central college block list (all countries, every rerun)
    college_blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(college_blocked)} addresses (all college campaigns)")
    already_sent_emails |= college_blocked
    bounced = load_bounce_and_unsubscribe_set()
    print(f"[Do-not-email] Hard bounces + unsubscribes: {len(bounced)} addresses (Elastic)")
    already_sent_emails |= bounced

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
        if not aishe:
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


def record_sent_status(db_path, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None):
    conn = sqlite3.connect(str(db_path))
    init_tracking_db(conn)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO email_sent
            (email, company_name, from_profile, subject, status, error_message, message_id, entity_key)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message, message_id, entity_key))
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
    if count_done <= 0 or not milestones:
        return None
    matched = [m for m in milestones if count_done % m["every"] == 0]
    if not matched:
        return None
    best = max(matched, key=lambda m: m["every"])
    return best["every"], best["pause_seconds"]


def apply_placeholders(text, college_name="", calendar_link=""):
    name = (college_name or "").strip() or "your college"
    cal = (calendar_link or "").strip() or "#"
    return (
        text.replace("{{college_name}}", name)
        .replace("[College Name]", name)
        .replace("{College}", name)
        .replace("{{company_name}}", name)
        .replace("{{calendar_link}}", cal)
        .replace("[Calendar Link]", cal)
    )


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 bcc_email=None, reply_to=None):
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
    }


def send_one(transport, to_email, subject, html_body, bcc_email=None):
    if transport["send_method"] == "smtp":
        return send_via_smtp(
            transport["smtp"], transport["sender_email"], transport["sender_name"],
            to_email, subject, html_body, bcc_email=bcc_email,
            reply_to=transport.get("reply_to"),
        )
    return send_via_api(
        transport["api_key"], transport["sender_email"], transport["sender_name"],
        to_email, subject, html_body, bcc_email=bcc_email,
        reply_to=transport.get("reply_to"),
    )


def send_college_emails(cfg, dry_run=False, limit=None, test_to=None, no_prompt=False,
                        gmail_no_verify=False, no_verify=False):
    skip_verify = gmail_no_verify or no_verify
    transport = validate_credentials(cfg)
    run_bounce_sync()
    db_path = resolve_db_path(cfg)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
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
    candidates = get_college_candidates(db_path, pool_limit, gmail_only=gmail_no_verify)
    rate_limits = load_rate_limits(cfg)
    raw_min_score = campaign.get("gmail_unknown_min_score", 0.77)
    gmail_unknown_min_score = (
        float(raw_min_score) if raw_min_score not in (None, "") else None
    )

    print("=" * 70)
    print(f"=== {campaign_label} ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Database]    : {db_path}")
    if gmail_no_verify:
        print(f"[Mode]        : GMAIL ONLY, no verification; cycle cap {cycle_limit}")
    elif no_verify:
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
        subject = apply_placeholders(subject_template, sample["company_name"], calendar_link)
        body = apply_placeholders(template_html, sample["company_name"], calendar_link)
        print(f"\n[TEST SEND] college={sample['company_name']} -> {test_to}")
        try:
            msg_id = send_one(transport, test_to.strip(), subject, body)
            print(f"  [OK] id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        return

    if dry_run:
        subject = apply_placeholders(subject_template, "Test College", calendar_link)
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

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0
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
        elif no_verify:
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
                more = get_college_candidates(
                    db_path, max(verify_chunk * 3, verify_chunk),
                    gmail_only=gmail_no_verify,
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
                    )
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
                college_name = candidate["company_name"]
                entity_key = candidate.get("entity_key") or ""
                subject = apply_placeholders(subject_template, college_name, calendar_link)
                body = apply_placeholders(template_html, college_name, calendar_link)
                send_attempts += 1
                should_bcc = bool(monitor_email and send_attempts == 1)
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
                    console.writeln(f"  OK  {college_name} | {email} | id={msg_id}")
                    record_sent_status(
                        db_path, email, college_name, transport["sender_email"],
                        subject, "sent", None, str(msg_id), entity_key=entity_key,
                    )
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {college_name} | {email} | {e}")
                    record_sent_status(
                        db_path, email, college_name, transport["sender_email"],
                        subject, "failed", str(e), None, entity_key=entity_key,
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
        cycle_log.close()

    print(
        f"\n[Finished] {campaign_label}: sent {sent_in_cycle}, failed {failed_in_cycle}, "
        f"invalid {invalid_in_cycle}."
    )
    print(f"[Log] {log_path}")
    print("[Next] Run the same command again for the next cycle.")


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
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    send_college_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        gmail_no_verify=args.gmail_no_verify,
        no_verify=args.no_verify,
    )
    run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
