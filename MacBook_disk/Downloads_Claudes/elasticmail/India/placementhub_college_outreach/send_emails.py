#!/usr/bin/env python3
"""
PlacementHub college outreach — dual emails to form candidates.

Source: data/candidates.db (recipients: name, email)
Tracking: data/college_outreach_sent.db (per-campaign tables)
Send: Elastic Email transactional API (same account as sibling India campaigns).

Usage:
  python3 send_emails.py --campaign both --no-prompt
  python3 send_emails.py --campaign campaign_1 --no-prompt
  python3 send_emails.py --campaign campaign_2 --no-prompt
  python3 send_emails.py --campaign both --test-to csgorama@gmail.com --no-prompt
  python3 send_emails.py --campaign both --dry-run --limit 5
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
import time
from pathlib import Path

import requests

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
DEFAULT_SOURCE_DB = PROJECT_DIR / "data" / "candidates.db"
DEFAULT_TRACKING_DB = PROJECT_DIR / "data" / "college_outreach_sent.db"
CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [16, 24],
    "milestones": [{"every": 50, "pause_seconds": [45, 75]}],
}


def load_config(config_path=None, campaign=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if campaign and campaign != "both":
        cfg["active_campaign"] = campaign
    return _apply_active_campaign(cfg), path


def _apply_active_campaign(cfg):
    active = (cfg.get("active_campaign") or "").strip()
    campaigns = cfg.get("campaigns") or {}
    if active and campaigns:
        if active not in campaigns:
            raise ValueError(f"active_campaign '{active}' not found in campaigns")
        merged = dict(cfg.get("campaign") or {})
        merged.update(campaigns[active])
        merged["id"] = active
        cfg = dict(cfg)
        cfg["campaign"] = merged
    return cfg


def _project_path(raw, default):
    text = (raw or "").strip()
    if not text:
        return default
    path = Path(text)
    return path if path.is_absolute() else PROJECT_DIR / path


def resolve_source_db(cfg):
    return _project_path((cfg.get("database") or {}).get("path"), DEFAULT_SOURCE_DB)


def resolve_tracking_db(cfg):
    return _project_path((cfg.get("tracking") or {}).get("path"), DEFAULT_TRACKING_DB)


def resolve_source_table(cfg):
    return ((cfg.get("database") or {}).get("table") or "recipients").strip() or "recipients"


def campaign_ids(cfg, requested):
    campaigns = cfg.get("campaigns") or {}
    if not campaigns:
        raise ValueError("mail_config.json has no campaigns")
    req = (requested or cfg.get("active_campaign") or "both").strip().lower()
    if req in ("both", "all"):
        # Prefer campaign_1 then campaign_2 when present
        ordered = [c for c in ("campaign_1", "campaign_2") if c in campaigns]
        for key in campaigns:
            if key not in ordered:
                ordered.append(key)
        return ordered
    if req not in campaigns:
        raise ValueError(f"Unknown campaign '{requested}'. Options: {', '.join(campaigns)} or both")
    return [req]


def init_tracking_table(conn, table):
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {table} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL COLLATE NOCASE,
            name TEXT,
            subject TEXT,
            status TEXT,
            error_message TEXT,
            message_id TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(email)
        )
        """
    )
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{table}_email ON {table}(email)"
    )
    conn.commit()


def validate_credentials(cfg, campaign_cfg=None):
    ee = cfg.get("elasticemail") or {}
    api_key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or ee.get("api_key") or "").strip()
    sender = ee.get("sender") or {}
    campaign_cfg = campaign_cfg or cfg.get("campaign") or {}
    sender_email = (sender.get("email") or "").strip()
    sender_name = (
        (campaign_cfg.get("sender_name") or "").strip()
        or (sender.get("name") or "PlacementHub").strip()
    )
    reply_to = (
        (campaign_cfg.get("reply_to") or "").strip()
        or (sender.get("reply_to") or "").strip()
        or None
    )
    send_method = (cfg.get("send_method") or "api").strip().lower()
    if not sender_email:
        raise ValueError("Set elasticemail.sender.email in mail_config.json")
    if send_method != "api":
        raise ValueError("This campaign uses Elastic Email API only (send_method=api)")
    if not api_key or api_key.startswith("YOUR_"):
        raise ValueError("Set elasticemail.api_key in mail_config.json")
    return {
        "api_key": api_key,
        "sender_email": sender_email,
        "sender_name": sender_name,
        "reply_to": reply_to,
    }


def load_template(campaign_cfg):
    rel = (campaign_cfg.get("template_html") or "").strip()
    if not rel:
        raise ValueError("campaign.template_html is required")
    path = Path(rel)
    if not path.is_absolute():
        path = PROJECT_DIR / path
    if not path.is_file():
        raise FileNotFoundError(f"Email template not found: {path}")
    return path.read_text(encoding="utf-8")


def display_name(name):
    text = " ".join((name or "").split())
    return text if text else "there"


def apply_placeholders(text, name):
    dn = display_name(name)
    return (
        (text or "")
        .replace("{Name}", dn)
        .replace("{name}", dn)
        .replace("{{name}}", dn)
        .replace("{{Name}}", dn)
    )


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 reply_to=None):
    headers = {
        "X-ElasticEmail-ApiKey": api_key,
        "Content-Type": "application/json",
    }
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
        json={"Recipients": {"To": [to_email]}, "Content": content},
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


def load_pending(source_db, source_table, track_conn, tracking_table, limit):
    already = {
        (r[0] or "").strip().lower()
        for r in track_conn.execute(
            f"SELECT email FROM {tracking_table} WHERE status = 'sent'"
        )
    }
    src = sqlite3.connect(str(source_db))
    try:
        rows = src.execute(
            f"SELECT email, name FROM {source_table} ORDER BY id"
        ).fetchall()
    finally:
        src.close()

    out = []
    for email, name in rows:
        e = (email or "").strip().lower()
        if not e or e in already:
            continue
        out.append({"email": e, "name": name or ""})
        if limit and limit > 0 and len(out) >= limit:
            break
    return out


def pause_between(rate_limits, sent_count, log):
    between = rate_limits.get("between_emails_seconds") or [16, 24]
    lo, hi = (between + [between[0]])[:2]
    delay = random.uniform(float(lo), float(hi))
    for mile in rate_limits.get("milestones") or []:
        every = int(mile.get("every") or 0)
        if every > 0 and sent_count > 0 and sent_count % every == 0:
            pause = mile.get("pause_seconds") or [45, 75]
            plo, phi = (pause + [pause[0]])[:2]
            extra = random.uniform(float(plo), float(phi))
            log(f"[Pause] Milestone {sent_count}: sleeping {extra:.0f}s")
            time.sleep(extra)
    time.sleep(delay)


def send_campaign(cfg, campaign_id, *, dry_run=False, limit=None, test_to=None,
                  no_prompt=False):
    cfg = dict(cfg)
    cfg["active_campaign"] = campaign_id
    cfg = _apply_active_campaign(cfg)
    campaign = cfg.get("campaign") or {}
    tracking_table = (campaign.get("tracking_table") or f"email_sent_{campaign_id}").strip()
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError(f"{campaign_id}: subject is required")

    transport = validate_credentials(cfg, campaign)
    template_html = load_template(campaign)
    source_db = resolve_source_db(cfg)
    source_table = resolve_source_table(cfg)
    tracking_db = resolve_tracking_db(cfg)
    rate_limits = cfg.get("rate_limits") or DEFAULT_RATE_LIMITS

    cycle_limit = limit
    if cycle_limit is None:
        cycle_limit = int((cfg.get("campaign") or {}).get("cycle_limit") or 0)

    track_conn = sqlite3.connect(str(tracking_db))
    init_tracking_table(track_conn, tracking_table)

    log_path = start_cycle_log(PROJECT_DIR / "logs", keep=CYCLE_LOG_KEEP)
    file_writer = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def banner():
        return (
            f"PlacementHub college outreach | {campaign_id} | "
            f"{campaign.get('label') or ''}\n"
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES, banner_fn=banner, file_writer=file_writer
    )

    def log(msg=""):
        console.writeln(msg)

    log(banner().rstrip())
    log(f"[Source]  {source_db} ({source_table})")
    log(f"[Track]   {tracking_db} ({tracking_table})")
    log(f"[From]    {transport['sender_name']} <{transport['sender_email']}>")
    log(f"[ReplyTo] {transport['reply_to'] or '(none)'}")
    log(f"[Subject] {subject_template}")
    log(f"[Log]     {log_path}")

    if test_to:
        name = "Test Recipient"
        subject = apply_placeholders(subject_template, name)
        body = apply_placeholders(template_html, name)
        log(f"[Test] Sending {campaign_id} to {test_to}")
        if dry_run:
            log("[Dry-run] Skipped send")
            track_conn.close()
            file_writer.close()
            return {"campaign": campaign_id, "sent": 0, "failed": 0, "pending": 0}
        if not no_prompt:
            input(f"Press Enter to send test ({campaign_id}) to {test_to}...")
        msg_id = send_via_api(
            transport["api_key"],
            transport["sender_email"],
            transport["sender_name"],
            test_to,
            subject,
            body,
            reply_to=transport["reply_to"],
        )
        log(f"[Test] OK message_id={msg_id}")
        track_conn.close()
        file_writer.close()
        return {"campaign": campaign_id, "sent": 1, "failed": 0, "pending": 0}

    pending = load_pending(
        source_db, source_table, track_conn, tracking_table, cycle_limit
    )
    log(f"[Pending] {len(pending)}" + (f" (limit {cycle_limit})" if cycle_limit else ""))
    if not pending:
        log("[Done] Nothing to send")
        track_conn.close()
        file_writer.close()
        return {"campaign": campaign_id, "sent": 0, "failed": 0, "pending": 0}

    if not no_prompt and not dry_run:
        input(f"Press Enter to send {len(pending)} emails for {campaign_id}...")

    sent = failed = 0
    for i, row in enumerate(pending, 1):
        email = row["email"]
        name = row["name"]
        subject = apply_placeholders(subject_template, name)
        body = apply_placeholders(template_html, name)
        try:
            if dry_run:
                msg_id = "dry-run"
                status = "dry_run"
            else:
                msg_id = send_via_api(
                    transport["api_key"],
                    transport["sender_email"],
                    transport["sender_name"],
                    email,
                    subject,
                    body,
                    reply_to=transport["reply_to"],
                )
                status = "sent"
            track_conn.execute(
                f"""
                INSERT INTO {tracking_table}
                    (email, name, subject, status, error_message, message_id)
                VALUES (?, ?, ?, ?, NULL, ?)
                ON CONFLICT(email) DO UPDATE SET
                    name=excluded.name,
                    subject=excluded.subject,
                    status=excluded.status,
                    error_message=NULL,
                    message_id=excluded.message_id,
                    sent_at=CURRENT_TIMESTAMP
                """,
                (email, name, subject, status, str(msg_id)),
            )
            track_conn.commit()
            sent += 1
            log(f"[{i}/{len(pending)}] OK {email}")
        except Exception as exc:
            failed += 1
            track_conn.execute(
                f"""
                INSERT INTO {tracking_table}
                    (email, name, subject, status, error_message, message_id)
                VALUES (?, ?, ?, 'failed', ?, NULL)
                ON CONFLICT(email) DO UPDATE SET
                    name=excluded.name,
                    subject=excluded.subject,
                    status='failed',
                    error_message=excluded.error_message,
                    message_id=NULL,
                    sent_at=CURRENT_TIMESTAMP
                """,
                (email, name, subject, str(exc)[:500]),
            )
            track_conn.commit()
            log(f"[{i}/{len(pending)}] FAIL {email}: {exc}")

        if not dry_run and i < len(pending):
            pause_between(rate_limits, sent, log)

    log(f"[Summary] {campaign_id}: sent={sent} failed={failed}")
    track_conn.close()
    file_writer.close()
    return {"campaign": campaign_id, "sent": sent, "failed": failed, "pending": len(pending)}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send PlacementHub college outreach emails (campaign_1 / campaign_2 / both)"
    )
    parser.add_argument(
        "--campaign",
        default="both",
        help="campaign_1 | campaign_2 | both (default: both)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None, help="Send sample(s) only to this address")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max recipients per campaign (default: campaign.cycle_limit; 0 = all)",
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    ids = campaign_ids(cfg, args.campaign)
    print(f"[Campaigns] {', '.join(ids)}")

    results = []
    for cid in ids:
        results.append(
            send_campaign(
                cfg,
                cid,
                dry_run=args.dry_run,
                limit=args.limit,
                test_to=args.test_to,
                no_prompt=args.no_prompt,
            )
        )
        if len(ids) > 1 and not args.test_to:
            print("")

    print("\n=== Totals ===")
    for r in results:
        print(
            f"  {r['campaign']}: sent={r['sent']} failed={r['failed']} "
            f"(batch pending was {r['pending']})"
        )
    return 0 if all(r["failed"] == 0 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
