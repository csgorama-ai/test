#!/usr/bin/env python3
"""
Program Manager / Senior Technology Leadership job outreach (India + Middle East)
(India technology, delivery and GCC operations).

Same flow as the country GCC senders: Elastic Email verify-then-send,
shared do_not_email blocklist, per-company cap, local tracking DB.

Source: data/program_manager_companies.db (companies + emails), filled by
import_companies.py. Add future companies by re-running the import.
"""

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
import smtplib
import sqlite3
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES
from email_quality import classify_email
from import_companies import domain_core, email_matches_company
from elastic_verify import (
    DEFAULT_VERIFY_CHUNK,
    VerifyQuotaError,
    is_sendable_verify_result,
    verify_emails_bulk,
)

import sys as _sys
_ELASTICMAIL_ROOT = Path(__file__).resolve().parents[2]
if str(_ELASTICMAIL_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_ELASTICMAIL_ROOT))
from do_not_email import (
    load_do_not_email_set, import_emails_from_file, DEFAULT_IMPORT_FILE, is_company_blocked,
    ALREADY_SENT_REASON,
)
from sync_elastic_bounces import run_bounce_sync

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
TRACKING_DB = PROJECT_DIR / "program_manager_sent.db"
DEFAULT_SOURCE_DB = PROJECT_DIR / "data" / "program_manager_companies.db"

CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
# 0 / None = send all pending.
DEFAULT_CYCLE_LIMIT = 0
DEFAULT_MAX_EMAILS_PER_COMPANY = 5

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 3],
    "milestones": [{"every": 100, "pause_seconds": [15, 25]}],
}


def load_config(config_path=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), path


def _project_path(raw, default):
    text = (raw or "").strip()
    if not text:
        return default
    path = Path(text)
    return path if path.is_absolute() else PROJECT_DIR / path


def resolve_tracking_db(cfg):
    return _project_path((cfg.get("tracking") or {}).get("path"), TRACKING_DB)


def resolve_sources(cfg):
    sources = (cfg.get("database") or {}).get("sources") or []
    if not sources:
        sources = [{"label": "Program Manager Outreach", "path": str(DEFAULT_SOURCE_DB)}]
    out = []
    for src in sources:
        path = _project_path(src.get("path"), DEFAULT_SOURCE_DB)
        out.append({"label": (src.get("label") or path.stem).strip(), "path": str(path),
                    "template_html": (src.get("template_html") or "").strip()})
    return out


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
            entity_key TEXT,
            source_db TEXT
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_leadership_email_sent_entity ON email_sent(entity_key)"
    )
    conn.commit()


def clean_email(raw_email):
    """Drop only hard-invalid/blocked addresses; Elastic verification is the gate."""
    if is_company_blocked(raw_email):
        return ""
    quality = classify_email(raw_email)
    if quality["status"] in {"invalid", "blocked"}:
        return ""
    return quality["email"] or ""


def _table_exists(conn, table):
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone())


def company_key_from_entity_key(entity_key: str):
    """Program Manager Outreach:crm:12:345 -> Program Manager Outreach:crm:12"""
    if not entity_key:
        return None
    parts = str(entity_key).split(":")
    if len(parts) >= 3 and parts[1] == "crm":
        return f"{parts[0]}:crm:{parts[2]}"
    return None


def _load_sent_counts_per_company(track_conn) -> dict:
    counts: dict[str, int] = {}
    try:
        rows = track_conn.execute(
            "SELECT entity_key FROM email_sent WHERE status = 'sent' AND email IS NOT NULL"
        )
    except sqlite3.Error:
        return counts
    for (ek,) in rows:
        key = company_key_from_entity_key(ek)
        if key:
            counts[key] = counts.get(key, 0) + 1
    return counts


def _load_candidates_from_db(
    conn,
    label,
    run_limit,
    already_sent,
    seen,
    max_emails_per_company=DEFAULT_MAX_EMAILS_PER_COMPANY,
    prior_company_counts=None,
    require_company_domain=True,
):
    """companies + emails; at most max_emails_per_company per company."""
    out = []
    if not (_table_exists(conn, "companies") and _table_exists(conn, "emails")):
        return out
    per_company = dict(prior_company_counts or {})
    email_cols = {r[1] for r in conn.execute("PRAGMA table_info(emails)")}
    # DBs not built by import_companies.py have no matches_domain: same check in Python
    check_domain_here = require_company_domain and "matches_domain" not in email_cols
    domain_filter = "AND e.matches_domain = 1" if require_company_domain and not check_domain_here else ""
    rows = conn.execute(
        f"""
        SELECT c.id AS company_id, c.name AS company_name, c.website AS website,
               e.id AS email_row_id, e.email AS email
        FROM companies c
        JOIN emails e ON e.company_id = c.id
        WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
          {domain_filter}
        ORDER BY c.id ASC, e.id ASC
        """
    )
    for r in rows:
        if len(out) >= run_limit:
            break
        email = clean_email(r["email"])
        if not email or email in already_sent or email in seen:
            continue
        if check_domain_here and not email_matches_company(email, domain_core(r["website"])):
            continue
        company_key = f"{label}:crm:{r['company_id']}"
        if max_emails_per_company > 0 and per_company.get(company_key, 0) >= max_emails_per_company:
            continue
        seen.add(email)
        out.append({
            "email": email,
            "company_name": (r["company_name"] or "").strip() or "your organisation",
            "website": r["website"] or "",
            "entity_key": f"{label}:crm:{r['company_id']}:{r['email_row_id']}",
            "source_db": label,
        })
        per_company[company_key] = per_company.get(company_key, 0) + 1
    return out


def get_candidates(
    sources, tracking_db, run_limit=None, blocked_emails=None,
    max_emails_per_company=DEFAULT_MAX_EMAILS_PER_COMPANY,
    require_company_domain=True,
):
    """Load unsent candidates. run_limit=None or <=0 means no cap."""
    blocked = blocked_emails if blocked_emails is not None else set()
    track = sqlite3.connect(str(tracking_db))
    init_tracking_db(track)
    already_sent = {
        r[0]
        for r in track.execute(
            "SELECT LOWER(TRIM(email)) FROM email_sent "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    prior_company_counts = _load_sent_counts_per_company(track)
    track.close()

    candidates = []
    seen = set()
    target = None if run_limit is None or int(run_limit) <= 0 else max(1, int(run_limit))

    for src in sources:
        if target is not None and len(candidates) >= target:
            break
        path = Path(src["path"])
        label = src["label"]
        if not path.exists():
            print(f"[Warn] Missing DB: {path} (run import_companies.py first)")
            continue
        remaining = 10**9 if target is None else (target - len(candidates))
        conn = sqlite3.connect(str(path))
        conn.row_factory = sqlite3.Row
        try:
            batch = _load_candidates_from_db(
                conn, label, remaining, already_sent | blocked, seen,
                max_emails_per_company=max_emails_per_company,
                prior_company_counts=prior_company_counts,
                require_company_domain=require_company_domain,
            )
            candidates.extend(batch)
            print(f"[Source] {label}: +{len(batch)}  [{path.name}]")
        finally:
            conn.close()

    if blocked:
        print(f"[Do-not-email] Active shared blocklist size: {len(blocked)}")
    return candidates


def record_sent_status(tracking_db, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None, source_db=None):
    conn = sqlite3.connect(str(tracking_db))
    init_tracking_db(conn)
    conn.execute("""
        INSERT OR REPLACE INTO email_sent
            (email, company_name, from_profile, subject, status, error_message,
             message_id, entity_key, source_db)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message,
          message_id, entity_key, source_db))
    conn.commit()
    conn.close()


def load_template(cfg, project_dir, rel=None):
    """Campaign letter, or rel (a source's own template_html) when given."""
    campaign = cfg.get("campaign") or {}
    rel = (rel or campaign.get("template_html") or "templates/email_draft.html").strip()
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


def apply_placeholders(text, company_name=""):
    name = (company_name or "").strip() or "your organisation"
    return (
        text.replace("{{company_name}}", name)
        .replace("[Company]", name)
        .replace("{Company}", name)
        .replace("{company}", name)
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
        raise ValueError("Set elasticemail.sender.email in mail_config.json")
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


def list_sources(cfg):
    sources = resolve_sources(cfg)
    print("=" * 70)
    print(f"Program Manager Outreach sources ({len(sources)})")
    print("=" * 70)
    for src in sources:
        path = Path(src["path"])
        if not path.exists():
            print(f"  [MISSING] {src['label']} | {path}")
            continue
        conn = sqlite3.connect(str(path))
        try:
            companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
            with_email = conn.execute("SELECT COUNT(DISTINCT company_id) FROM emails").fetchone()[0]
            emails = conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
            matching = conn.execute(
                "SELECT COUNT(*) FROM emails WHERE matches_domain = 1"
            ).fetchone()[0]
        finally:
            conn.close()
        print(f"  [OK] {src['label']} | {path}")
        print(f"       companies={companies} with_email={with_email} "
              f"emails={emails} company_domain_emails={matching}")
    return sources


def send_leadership_emails(cfg, dry_run=False, limit=None, test_to=None, no_prompt=False,
                           no_verify=False):
    transport = validate_credentials(cfg)
    tracking_db = resolve_tracking_db(cfg)
    tracking_db.parent.mkdir(parents=True, exist_ok=True)

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    raw_limit = limit if limit is not None else campaign.get("cycle_limit", DEFAULT_CYCLE_LIMIT)
    try:
        cycle_limit = int(raw_limit)
    except (TypeError, ValueError):
        cycle_limit = 0
    unlimited = cycle_limit <= 0
    campaign_label = (campaign.get("label") or "Program Manager Outreach").strip()
    require_company_domain = bool(campaign.get("require_company_domain", True))
    template_html = load_template(cfg, PROJECT_DIR)
    sources = resolve_sources(cfg)
    source_templates = {
        s["label"]: load_template(cfg, PROJECT_DIR, s["template_html"])
        for s in sources if s.get("template_html")
    }

    run_bounce_sync()
    try:
        import_stats = import_emails_from_file(DEFAULT_IMPORT_FILE)
        print(
            f"[Do-not-email] Shared table ready: {import_stats['total_in_table']} addresses "
            f"(+{import_stats['inserted']} new from gcc_mailer_emails.txt)"
        )
    except Exception as e:
        print(f"[Do-not-email] Warning: could not refresh import: {e}")
    # Different letter from the GCC campaign: GCC recipients may still get this one
    # (bounces, unsubscribes, responders and prefilter-invalid stay blocked).
    skip_gcc_sent = bool(campaign.get("block_already_sent_gcc", True))
    also_send = {str(r).strip() for r in campaign.get("also_send_verify_results") or [] if str(r).strip()}
    blocked_emails = load_do_not_email_set(
        exclude_reasons=() if skip_gcc_sent else (ALREADY_SENT_REASON,)
    )

    try:
        max_emails_per_company = int(
            campaign.get("max_emails_per_company", DEFAULT_MAX_EMAILS_PER_COMPANY)
        )
    except (TypeError, ValueError):
        max_emails_per_company = DEFAULT_MAX_EMAILS_PER_COMPANY
    if max_emails_per_company < 0:
        max_emails_per_company = DEFAULT_MAX_EMAILS_PER_COMPANY

    verify_chunk = int(campaign.get("verify_chunk") or DEFAULT_VERIFY_CHUNK)
    send_cap = 10**9 if unlimited else max(1, cycle_limit)
    pool_limit = None if unlimited else max(cycle_limit * 3, cycle_limit + verify_chunk)

    def load_pool(run_limit):
        return get_candidates(
            sources,
            tracking_db,
            run_limit,
            blocked_emails=blocked_emails,
            max_emails_per_company=max_emails_per_company,
            require_company_domain=require_company_domain,
        )

    candidates = load_pool(pool_limit)
    rate_limits = load_rate_limits(cfg)

    print("=" * 70)
    print(f"=== {campaign_label} ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Tracking DB] : {tracking_db}")
    if no_verify:
        print("[Mode]        : NO VERIFICATION - send all pre-filtered candidates")
    else:
        print(f"[Mode]        : verify {verify_chunk} then send Valid only")
    print(f"[Scope]       : {'FULL - all pending' if unlimited else f'send up to {cycle_limit}'}")
    print(f"[Domain]      : {'company-domain emails only' if require_company_domain else 'all emails'}")
    print(f"[Do-not-email]: {len(blocked_emails)} blocked")
    print(f"[Per company] : max {max_emails_per_company} email(s)")
    if also_send:
        print(f"[Verify rule] : also send {', '.join(sorted(also_send))} (besides Valid)")
    print(f"[Candidates]  : {len(candidates)} pooled")
    print("=" * 70)

    if test_to:
        if not candidates:
            print("[Status] No unsent candidates available.")
            return
        sample = candidates[0]
        subject = apply_placeholders(subject_template, sample["company_name"])
        body = apply_placeholders(
            source_templates.get(sample.get("source_db"), template_html), sample["company_name"]
        )
        print(f"\n[TEST SEND] {sample['company_name']} ({sample['email']}) -> {test_to}")
        try:
            msg_id = send_one(transport, test_to.strip(), subject, body)
            print(f"  [OK] id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        return

    if dry_run:
        subject = apply_placeholders(subject_template, "Test Company")
        body = apply_placeholders(template_html, "Test Company")
        test_email = "sandeepjain200019@gmail.com"
        try:
            msg_id = send_one(transport, test_email, subject, body, bcc_email=monitor_email)
            print(f"[DRY RUN] Sent to {test_email}. id={msg_id}")
        except Exception as e:
            print(f"[DRY RUN] Failed: {e}")
        return

    if not candidates:
        print("[Status] No unsent Program Manager outreach emails remaining.")
        return

    if transport["send_method"] != "api" and not no_verify:
        raise ValueError("Email verification requires send_method 'api'.")

    if not no_prompt:
        print(
            f"\nPress ENTER to verify-then-send "
            f"{'ALL pending' if unlimited else f'up to {cycle_limit}'} "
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
        print(f"\n[{time.strftime('%H:%M:%S')}] Starting verify-then-send (no prompt)...")

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0
    log_path = start_cycle_log(keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Program Manager Outreach verify+send | "
            f"sent {sent_in_cycle} | failed {failed_in_cycle} | invalid {invalid_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    try:
        console.writeln(
            f"[Cycle] Verify {verify_chunk} -> send Valid. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        offset = 0
        chunk_num = 0
        while sent_in_cycle < send_cap:
            if offset >= len(candidates):
                more = load_pool(max(verify_chunk * 3, verify_chunk))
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
                if is_sendable_verify_result(result) or (result or "").split(" ", 1)[0] in also_send:
                    to_send.append(candidate)
                else:
                    console.writeln(
                        f"  SKIP {candidate['company_name']} | {email} | verify={result}"
                    )
                    record_sent_status(
                        tracking_db, email, candidate["company_name"], transport["sender_email"],
                        "(not sent - failed verification)", "invalid",
                        f"verify:{result}", None,
                        entity_key=candidate.get("entity_key") or "",
                        source_db=candidate.get("source_db") or "",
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
                source_db = candidate.get("source_db") or ""
                entity_key = candidate.get("entity_key") or ""
                subject = apply_placeholders(subject_template, company_name)
                body = apply_placeholders(
                    source_templates.get(candidate.get("source_db"), template_html), company_name
                )
                send_attempts += 1
                should_bcc = bool(monitor_email and send_attempts == 1)
                bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [{sent_in_cycle + 1}] "
                    f"{company_name} -> {email}{bcc_tag}"
                )
                try:
                    msg_id = send_one(
                        transport, email, subject, body,
                        bcc_email=monitor_email if should_bcc else None,
                    )
                    console.writeln(f"  OK  {company_name} | {email} | id={msg_id}")
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        subject, "sent", None, str(msg_id),
                        entity_key=entity_key, source_db=source_db,
                    )
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {company_name} | {email} | {e}")
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        subject, "failed", str(e), None,
                        entity_key=entity_key, source_db=source_db,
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
    print("[Next] Import new companies with import_companies.py, then run again.")


def main():
    parser = argparse.ArgumentParser(
        description="Program Manager / Senior Technology Leadership job outreach (India + Middle East)"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap how many to send this run. Omit or 0 = all pending",
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip Elastic verification (use while verify is blocked by plan limits)",
    )
    parser.add_argument(
        "--list-sources",
        action="store_true",
        help="Show source DB counts and exit",
    )
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    if args.list_sources:
        list_sources(cfg)
        return
    send_leadership_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        no_verify=args.no_verify,
    )
    run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
