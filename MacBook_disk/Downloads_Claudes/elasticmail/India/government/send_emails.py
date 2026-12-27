#!/usr/bin/env python3
"""Send Internsafar outreach to published government department contacts.

Same Elastic Email flow as the India college campaigns. Recipients come from
the iGOT contact database. A row is eligible only when it has an email.
Tracking is stored separately from the scrape database.

    python3 send_emails.py --test-to you@example.com
    python3 send_emails.py --campaign campaign_1 --limit 500 --no-prompt
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import smtplib
import sqlite3
import sys
import time
import urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

PROJECT_DIR = Path(__file__).resolve().parent
COLLEGES_DIR = PROJECT_DIR.parent / "colleges"
ELASTICMAIL_ROOT = PROJECT_DIR.parents[1]
for path in (ELASTICMAIL_ROOT, COLLEGES_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from console_refresh import RollingConsole  # noqa: E402
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES  # noqa: E402
from elastic_verify import (  # noqa: E402
    DEFAULT_VERIFY_CHUNK,
    VerifyQuotaError,
    is_sendable_gmail_unknown,
    is_sendable_verify_result,
    verify_emails_bulk,
)
from do_not_email import load_bounce_and_unsubscribe_set, refresh_and_load_college_block  # noqa: E402
from sync_elastic_bounces import run_bounce_sync  # noqa: E402

DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
SOURCE_DB = Path("/Users/sandeepjain/Downloads/Claudes/IASGovt/data/igod_contacts.db")
TRACKING_DB = PROJECT_DIR / "data" / "govt_sent.db"

CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
DEFAULT_BATCH_SIZE = 100
TRACKING_TABLE = "email_sent"

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 3],
    "milestones": [{"every": 100, "pause_seconds": [15, 25]}],
}

SKIP_LOCAL_PARTS = (
    "noreply", "no-reply", "donotreply", "abuse", "postmaster", "webmaster",
    "hostmaster", "mailer-daemon", "bounce",
)
BLOCKED_DOMAIN_SUBSTRINGS = (
    "wix", "wixpress", "sentry", "example.com", "example.org", "test.com",
)


def load_config(config_path=None, campaign=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(f"mail_config.json not found: {path}")
    with path.open(encoding="utf-8") as handle:
        cfg = json.load(handle)
    if campaign:
        cfg["active_campaign"] = campaign
    return _apply_active_campaign(cfg), path


def _apply_active_campaign(cfg):
    global TRACKING_TABLE
    campaigns = cfg.get("campaigns") or {}
    active = (cfg.get("active_campaign") or "").strip()
    if campaigns and active:
        if active not in campaigns:
            raise ValueError(f"active_campaign '{active}' not found in campaigns")
        cfg["campaign"] = {**(cfg.get("campaign") or {}), **campaigns[active], "id": active}
    campaign = cfg.get("campaign") or {}
    TRACKING_TABLE = (campaign.get("tracking_table") or "email_sent").strip()
    database_path = (campaign.get("database_path") or "").strip()
    if database_path:
        cfg.setdefault("database", {})["path"] = database_path
    return cfg


def resolve_source_db(cfg):
    raw = ((cfg.get("database") or {}).get("path") or "").strip()
    return Path(raw) if raw else SOURCE_DB


def resolve_tracking_db(cfg):
    raw = ((cfg.get("tracking") or {}).get("path") or "").strip()
    return Path(raw) if raw else TRACKING_DB


def init_tracking_db(conn):
    conn.execute(f"""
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
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TRACKING_TABLE}_email ON {TRACKING_TABLE}(email)"
    )
    conn.commit()


def clean_email(raw_email):
    if not raw_email:
        return ""
    text = urllib.parse.unquote(str(raw_email)).strip().lower()
    match = re.search(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", text)
    if not match:
        return ""
    email = match.group(0).rstrip(".")
    local, _, domain = email.partition("@")
    if not local or not domain or "." not in domain:
        return ""
    if any(local.startswith(bad) for bad in SKIP_LOCAL_PARTS):
        return ""
    if any(bad in domain for bad in BLOCKED_DOMAIN_SUBSTRINGS):
        return ""
    if domain.endswith(".gov") or domain.endswith(".nic") or domain.endswith(".ac"):
        return ""
    return email


def get_candidates(source_db, tracking_db, run_limit):
    if not source_db.exists():
        raise FileNotFoundError(f"Contact database not found: {source_db}")
    tracking_db.parent.mkdir(parents=True, exist_ok=True)
    track = sqlite3.connect(str(tracking_db))
    init_tracking_db(track)
    already = {
        row[0]
        for row in track.execute(
            f"SELECT LOWER(TRIM(email)) FROM {TRACKING_TABLE} "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    track.close()
    blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(blocked)} addresses")
    already |= blocked
    bounced = load_bounce_and_unsubscribe_set()
    print(f"[Do-not-email] Hard bounces + unsubscribes: {len(bounced)} addresses")
    already |= bounced

    conn = sqlite3.connect(str(source_db))
    conn.row_factory = sqlite3.Row
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "legislators" in tables:
        rows = conn.execute(
            """
            SELECT email, name, designation, house, state
            FROM legislators
            WHERE email IS NOT NULL AND TRIM(email) != ''
            ORDER BY designation, state, name, email
            """
        )
    else:
        rows = conn.execute(
            """
            SELECT email, org_name, host
            FROM dept_contacts
            WHERE email IS NOT NULL AND TRIM(email) != ''
            ORDER BY org_name, email
            """
        )
    candidates = []
    seen = set()
    for row in rows:
        email = clean_email(row["email"])
        if not email or email in already or email in seen:
            continue
        seen.add(email)
        if "legislators" in tables:
            person = (row["name"] or "").strip()
            role = (row["designation"] or "").strip()
            name = f"{person} ({role})" if person else (role or "Member")
        else:
            name = (row["org_name"] or row["host"] or "your department").strip()
        candidates.append({"email": email, "company_name": name, "entity_key": email})
        if len(candidates) >= max(1, int(run_limit)):
            break
    conn.close()
    return candidates


def record_sent_status(tracking_db, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None):
    tracking_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(tracking_db))
    init_tracking_db(conn)
    conn.execute(f"""
        INSERT OR REPLACE INTO {TRACKING_TABLE}
            (email, company_name, from_profile, subject, status, error_message, message_id, entity_key)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message, message_id, entity_key))
    conn.commit()
    conn.close()


def load_template(cfg):
    rel = ((cfg.get("campaign") or {}).get("template_html") or "").strip()
    path = Path(rel)
    if not path.is_absolute():
        path = PROJECT_DIR / path
    if not path.exists():
        raise FileNotFoundError(f"Email template not found: {path}")
    return path.read_text(encoding="utf-8")


def load_rate_limits(cfg):
    raw = cfg.get("rate_limits") or {}
    between = raw.get("between_emails_seconds") or DEFAULT_RATE_LIMITS["between_emails_seconds"]
    milestones = raw.get("milestones") or DEFAULT_RATE_LIMITS["milestones"]
    return {"between_emails_seconds": between, "milestones": milestones}


def pick_seconds(bounds):
    if isinstance(bounds, (int, float)):
        return float(bounds)
    if not bounds:
        return 0
    if len(bounds) == 1:
        return float(bounds[0])
    return random.uniform(float(bounds[0]), float(bounds[1]))


def milestone_pause_after(count_done, milestones):
    matched = []
    for item in milestones:
        every = int(item.get("every") or 0)
        if every and count_done and count_done % every == 0:
            matched.append(item)
    if not matched:
        return None
    best = max(matched, key=lambda item: item["every"])
    return best["every"], best["pause_seconds"]


def validate_credentials(cfg):
    ee = cfg.get("elasticemail") or {}
    api_key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or ee.get("api_key") or "").strip()
    sender = ee.get("sender") or {}
    sender_email = (sender.get("email") or "").strip()
    sender_name = (sender.get("name") or "Sandeep Jain").strip()
    reply_to = (sender.get("reply_to") or "").strip() or None
    send_method = (cfg.get("send_method") or "api").strip().lower()
    smtp_cfg = cfg.get("smtp") or {}
    if not sender_email:
        raise ValueError("Set elasticemail.sender.email in mail_config.json")
    if send_method == "api" and (not api_key or api_key.startswith("YOUR_")):
        raise ValueError("Set elasticemail.api_key in mail_config.json")
    if send_method not in {"api", "smtp"}:
        raise ValueError("send_method must be 'api' or 'smtp'")
    return {
        "api_key": api_key,
        "sender_email": sender_email,
        "sender_name": sender_name,
        "reply_to": reply_to,
        "send_method": send_method,
        "smtp": smtp_cfg,
    }


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 bcc_email=None, reply_to=None):
    headers = {"X-ElasticEmail-ApiKey": api_key, "Content-Type": "application/json"}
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
        return data.get("TransactionID") or data.get("MessageID") or data.get("messageId") or str(data)
    return str(data)


def send_via_smtp(smtp_cfg, sender_email, sender_name, to_email, subject, html_body,
                  bcc_email=None, reply_to=None):
    host = smtp_cfg.get("host") or "smtp.elasticemail.com"
    port = int(smtp_cfg.get("port") or 2525)
    login = (smtp_cfg.get("login") or "").strip()
    password = (smtp_cfg.get("password") or "").strip()
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = to_email
    if reply_to:
        msg["Reply-To"] = reply_to
    if bcc_email:
        msg["Bcc"] = bcc_email
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    recipients = [to_email] + ([bcc_email] if bcc_email else [])
    with smtplib.SMTP(host, port, timeout=60) as server:
        if smtp_cfg.get("use_tls", True):
            server.starttls()
        server.login(login, password)
        server.sendmail(sender_email, recipients, msg.as_string())
    return f"smtp:{to_email}"


def send_one(transport, to_email, subject, html_body, bcc_email=None):
    if transport["send_method"] == "smtp":
        return send_via_smtp(
            transport["smtp"], transport["sender_email"], transport["sender_name"],
            to_email, subject, html_body, bcc_email=bcc_email, reply_to=transport.get("reply_to"),
        )
    return send_via_api(
        transport["api_key"], transport["sender_email"], transport["sender_name"],
        to_email, subject, html_body, bcc_email=bcc_email, reply_to=transport.get("reply_to"),
    )


def send_government_emails(cfg, limit=None, test_to=None, no_prompt=False, no_verify=False):
    transport = validate_credentials(cfg)
    run_bounce_sync()
    source_db = resolve_source_db(cfg)
    tracking_db = resolve_tracking_db(cfg)
    campaign = cfg.get("campaign") or {}
    subject = (campaign.get("subject") or "").strip()
    if not subject:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    cycle_limit = int(limit or campaign.get("cycle_limit") or DEFAULT_BATCH_SIZE)
    label = (campaign.get("label") or "Internsafar Government").strip()
    body = load_template(cfg)
    raw_verify = campaign.get("verify_chunk")
    try:
        verify_chunk = int(raw_verify) if raw_verify not in (None, "") else 0
    except (TypeError, ValueError):
        verify_chunk = 0
    if verify_chunk <= 0:
        verify_chunk = min(DEFAULT_VERIFY_CHUNK, max(50, cycle_limit * 3))
    pool_limit = max(cycle_limit * 3, cycle_limit + verify_chunk)
    candidates = get_candidates(source_db, tracking_db, pool_limit)
    rate_limits = load_rate_limits(cfg)
    raw_min_score = campaign.get("gmail_unknown_min_score", 0.77)
    gmail_unknown_min_score = float(raw_min_score) if raw_min_score not in (None, "") else None

    print("=" * 70)
    print(f"=== {label} ===")
    print("=" * 70)
    print(f"[Campaign]    : {campaign.get('id') or 'campaign'} | {campaign.get('template_html')}")
    print(f"[Subject]     : {subject}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Contacts]    : {source_db}")
    print(f"[Tracking]    : {tracking_db} / {TRACKING_TABLE}")
    print(f"[Candidates]  : {len(candidates)} pooled (send up to {cycle_limit})")
    print("=" * 70)

    if test_to:
        print(f"\n[TEST SEND] -> {test_to}")
        msg_id = send_one(transport, test_to.strip(), subject, body)
        print(f"  [OK] id={msg_id}")
        return

    if not candidates:
        print("[Status] No unsent government emails remaining.")
        return
    if not no_prompt:
        print(f"\nPress ENTER to send up to {cycle_limit} government emails, or type 'c' to cancel...")
        try:
            if input().strip().lower() == "c":
                print("Cancelled.")
                return
        except (EOFError, KeyboardInterrupt):
            pass

    sent = failed = invalid = attempts = 0
    log_path = start_cycle_log(PROJECT_DIR / "logs", keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Government Elastic Email | "
            f"sent {sent}/{cycle_limit} | failed {failed} | invalid {invalid} ==="
        )

    console = RollingConsole(max_lines=CONSOLE_MAX_LINES, banner_fn=banner, file_writer=cycle_log)
    try:
        console.writeln(
            f"[Cycle] {'No verification' if no_verify else f'Verify {verify_chunk}'}, "
            f"until {cycle_limit} sent. BCC on first send only: {monitor_email or '(none)'}"
        )
        offset = 0
        chunk_num = 0
        while sent < cycle_limit:
            if offset >= len(candidates):
                more = get_candidates(source_db, tracking_db, max(verify_chunk * 3, verify_chunk))
                if not more:
                    console.writeln("[Status] No more government contacts available.")
                    break
                candidates = more
                offset = 0
            chunk = candidates[offset:offset + verify_chunk]
            offset += len(chunk)
            if not chunk:
                break
            chunk_num += 1
            if no_verify:
                to_send = list(chunk)
                console.writeln(f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] {len(to_send)} emails")
            else:
                console.writeln(f"[{time.strftime('%H:%M:%S')}] [Verify chunk {chunk_num}] {len(chunk)} emails...")
                try:
                    verify_map = verify_emails_bulk(
                        transport["api_key"], [item["email"] for item in chunk], log_fn=console.writeln,
                    )
                except VerifyQuotaError as exc:
                    console.writeln(f"[Stop] Verification refused ({exc}). No addresses were marked.")
                    break
                to_send = []
                for item in chunk:
                    result = verify_map.get(item["email"].lower(), "Unknown")
                    if is_sendable_verify_result(result) or is_sendable_gmail_unknown(
                        item["email"], result, gmail_unknown_min_score
                    ):
                        to_send.append(item)
                    else:
                        console.writeln(f"  SKIP {item['company_name']} | {item['email']} | verify={result}")
                        record_sent_status(
                            tracking_db, item["email"], item["company_name"], transport["sender_email"],
                            "(not sent - failed verification)", "invalid", f"verify:{result}",
                            None, entity_key=item["entity_key"],
                        )
                        invalid += 1
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] {len(to_send)} sendable of {len(chunk)}"
                )
            for item in to_send:
                if sent >= cycle_limit:
                    break
                attempts += 1
                bcc = monitor_email if monitor_email and attempts == 1 else None
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] [{sent + 1}/{cycle_limit}] "
                    f"{item['company_name'][:50]} -> {item['email']}"
                    + (f" + BCC {bcc}" if bcc else "")
                )
                try:
                    msg_id = send_one(transport, item["email"], subject, body, bcc_email=bcc)
                    console.writeln(f"  OK  {item['email']} | id={msg_id}")
                    record_sent_status(
                        tracking_db, item["email"], item["company_name"], transport["sender_email"],
                        subject, "sent", None, str(msg_id), entity_key=item["entity_key"],
                    )
                    sent += 1
                except Exception as exc:
                    console.writeln(f"  FAIL {item['email']} | {exc}")
                    record_sent_status(
                        tracking_db, item["email"], item["company_name"], transport["sender_email"],
                        subject, "failed", str(exc), None, entity_key=item["entity_key"],
                    )
                    failed += 1
                milestone = milestone_pause_after(sent, rate_limits["milestones"])
                if milestone and sent < cycle_limit:
                    every, pause_bounds = milestone
                    pause_s = pick_seconds(pause_bounds)
                    if pause_s > 0:
                        console.writeln(f"[{time.strftime('%H:%M:%S')}] [Rate limit] pausing {pause_s:.0f}s")
                        time.sleep(pause_s)
                elif sent < cycle_limit:
                    gap = pick_seconds(rate_limits["between_emails_seconds"])
                    if gap > 0:
                        time.sleep(gap)
        console.writeln(f"[Finished] Sent {sent}, failed {failed}, invalid/skipped {invalid}.")
    finally:
        cycle_log.close()
    print(f"\n[Finished] {label}: sent {sent}, failed {failed}, invalid {invalid}.")
    print(f"[Log] {log_path}")


def main():
    parser = argparse.ArgumentParser(description="Send Internsafar emails to government contacts")
    parser.add_argument("--test-to", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--campaign", default=None)
    args = parser.parse_args()
    cfg, cfg_path = load_config(args.config, campaign=args.campaign)
    print(f"[Config] Loaded {cfg_path}")
    send_government_emails(
        cfg,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        no_verify=args.no_verify,
    )


if __name__ == "__main__":
    main()
