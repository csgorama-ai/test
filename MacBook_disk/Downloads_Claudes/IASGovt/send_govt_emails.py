#!/usr/bin/env python3
"""
Send outreach emails to india.gov.in officers via Brevo.

Queue: officers with a normalized email in the scrape DB, FIFO by officer id.
Tracks sends in the email_sent table (resumable; retries api_failed / delivery_failed).

Commands:
  python send_govt_emails.py --list
  python send_govt_emails.py --send-only
  python send_govt_emails.py --dry-run
  python send_govt_emails.py --test-send you@example.com
  python send_govt_emails.py --audit-brevo
"""

from __future__ import annotations

import argparse
import json
import logging
import smtplib
import sys
import time
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from zoneinfo import ZoneInfo

import project_paths  # noqa: F401 — sets up lib/ on sys.path

from brevo_mail import (
    audit_brevo_message,
    brevo_transport_from_config,
    ensure_brevo_sender_verified,
)
from india_govt_db import (
    connect_db,
    count_officers_with_email,
    count_sendable_officers,
    count_sent_emails,
    count_sent_today,
    fetch_officers_to_send,
    fetch_rows_for_brevo_audit,
    record_delivery_confirmed,
    record_delivery_failed,
    record_send_accepted,
    record_send_api_failure,
)
from project_paths import (
    BODY_TEMPLATES_DIR,
    DEFAULT_DB,
    DEFAULT_MAIL_CONFIG,
    DEFAULT_PIPELINE_CONFIG,
    PROJECT_ROOT,
    SUBJECT_TEMPLATES_DIR,
)

logger = logging.getLogger("send_govt_emails")
DEFAULT_EMAIL_SEND_DELAY = 10
SUMMARY_WIDTH = 62

HONORIFICS = ("shri", "smt", "dr", "prof", "ms", "mr", "mrs")


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def resolve_path(base: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    return (base / candidate).resolve()


def load_pipeline_config(mail_config: dict) -> dict:
    defaults = {
        "emails_per_run": 20,
        "email_send_delay": DEFAULT_EMAIL_SEND_DELAY,
        "daily_send_limit": 290,
        "daily_limit_timezone": "local",
    }
    raw = (mail_config.get("pipeline_config_file") or "config/pipeline_config.json").strip()
    path = resolve_path(PROJECT_ROOT, raw)
    if path.is_file():
        defaults.update(load_config(path))
    elif DEFAULT_PIPELINE_CONFIG.is_file():
        defaults.update(load_config(DEFAULT_PIPELINE_CONFIG))
    return defaults


def merge_config(mail_config: dict, pipeline: dict) -> dict:
    merged = dict(mail_config)
    for key in ("emails_per_run", "email_send_delay", "daily_send_limit", "daily_limit_timezone"):
        if key in pipeline:
            merged[key] = pipeline[key]
    return merged


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def resolve_timezone(tz_name: str):
    if (tz_name or "local").strip().lower() == "local":
        return datetime.now().astimezone().tzinfo
    return ZoneInfo(tz_name)


def day_window_utc(tz_name: str) -> tuple[str, str]:
    tz = resolve_timezone(tz_name)
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    return (
        start.astimezone(timezone.utc).isoformat(),
        end.astimezone(timezone.utc).isoformat(),
    )


def salutation(officer_name: str, designation: str) -> str:
    name = " ".join((officer_name or "").split()).strip()
    if not name:
        return "Sir/Madam"
    first = name.split()[0].lower().rstrip(".")
    if first in HONORIFICS and len(name.split()) > 1:
        return name
    designation_lower = (designation or "").lower()
    if "minister" in designation_lower:
        return name if first in HONORIFICS else f"Hon'ble {name}"
    return name if first in HONORIFICS else "Sir/Madam"


def load_subject_template(brevo_cfg: dict) -> str:
    explicit = (brevo_cfg.get("subject_template") or "").strip()
    if explicit:
        path = resolve_path(PROJECT_ROOT, explicit)
    else:
        html_file = (brevo_cfg.get("template_html") or "").strip()
        stem = Path(html_file or "govt_seed_intro.html").stem
        path = SUBJECT_TEMPLATES_DIR / f"{stem}.subject.txt"
    if path.is_file():
        raw = path.read_text(encoding="utf-8").strip()
        return raw.splitlines()[0].strip() if raw else ""
    return (brevo_cfg.get("subject") or "").strip()


def load_html_template(brevo_cfg: dict) -> str:
    html_file = (brevo_cfg.get("template_html") or "templates/bodies/govt_seed_intro.html").strip()
    path = resolve_path(PROJECT_ROOT, html_file)
    if not path.is_file():
        path = BODY_TEMPLATES_DIR / Path(html_file).name
    return path.read_text(encoding="utf-8").strip()


def render_subject(template: str, organization: str) -> str:
    org = " ".join((organization or "").split()).strip() or "Government of India"
    if len(org) > 120:
        org = org[:117].rstrip() + "..."
    return (
        (template or "")
        .replace("{{DepartmentOrMinistry}}", org)
        .replace("{{Organization}}", org)
        .replace("{{RecipientCompany}}", org)
        .strip()
    )


def render_html(template: str, row: dict) -> str:
    org = row.get("organization") or ""
    body = template
    body = body.replace("{{SalutationOrSirMadam}}", salutation(row.get("officer_name", ""), row.get("designation", "")))
    body = body.replace("{{DepartmentOrMinistry}}", org)
    body = body.replace("{{Organization}}", org)
    body = body.replace("{{OfficerName}}", row.get("officer_name") or "")
    body = body.replace("{{Designation}}", row.get("designation") or "")
    body = body.replace("{{SectionDivision}}", row.get("section_division") or "")
    return body


def resolve_mail_content(brevo_cfg: dict) -> dict:
    return {
        "subject_template": load_subject_template(brevo_cfg),
        "html_content": load_html_template(brevo_cfg),
        "sender": dict(brevo_cfg.get("sender") or {}),
        "api_key": brevo_cfg.get("api_key"),
    }


def mail_for_row(base_mail: dict, row: dict) -> dict:
    subject = render_subject(base_mail.get("subject_template", ""), row["organization"])
    html = render_html(base_mail.get("html_content", ""), dict(row))
    out = dict(base_mail)
    out["subject"] = subject
    out["html_content"] = html
    return out


def sleep_between_sends(seconds: float) -> None:
    if seconds <= 0:
        return
    wait = int(seconds) if float(seconds).is_integer() else round(seconds, 1)
    print(f"Sleeping for {wait} seconds before next send...", flush=True)
    logger.info("Sleeping for %s seconds before next send", wait)
    time.sleep(seconds)


def send_quota_for_run(
    conn,
    *,
    emails_per_run: int,
    daily_send_limit: int,
    daily_limit_timezone: str,
) -> tuple[int, int, int]:
    if daily_send_limit <= 0:
        return emails_per_run, 0, 0
    start_utc, end_utc = day_window_utc(daily_limit_timezone)
    sent_today = count_sent_today(conn, start_utc, end_utc)
    remaining = max(0, daily_send_limit - sent_today)
    return min(emails_per_run, remaining), sent_today, daily_send_limit


def log_summary(
    *,
    title: str,
    current: dict | None = None,
    cumulative: dict | None = None,
    footer: str | None = None,
) -> None:
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | %s", title)
    logger.info("=" * SUMMARY_WIDTH)
    if current:
        logger.info("Current run")
        for key, value in current.items():
            logger.info("  %-22s %s", f"{key}:", value)
        logger.info("-" * SUMMARY_WIDTH)
    if cumulative:
        logger.info("Cumulative (database)")
        for key, value in cumulative.items():
            logger.info("  %-22s %s", f"{key}:", value)
    if footer:
        logger.info("-" * SUMMARY_WIDTH)
        logger.info("%s", footer)
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("")


def cumulative_send_stats(conn, *, sent_today: int = 0, daily_cap: int = 0) -> dict:
    stats = {
        "Officers with email": count_officers_with_email(conn),
        "Ready to send": count_sendable_officers(conn),
        "Sent (all time)": count_sent_emails(conn),
    }
    if daily_cap > 0:
        stats["Sent today"] = f"{sent_today} / {daily_cap}"
        stats["Remaining today"] = max(0, daily_cap - sent_today)
    return stats


def print_send_history(conn, limit: int = 15) -> None:
    rows = conn.execute(
        """
        SELECT email, organization, officer_name, sent_at, delivery_result, message_id, send_error
        FROM email_sent
        ORDER BY COALESCE(sent_at, updated_at) DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    print()
    print(f"Recent send history ({limit}):")
    if not rows:
        print("  (none)")
        return
    for row in rows:
        extra = f" | {row['message_id']}" if row["message_id"] else ""
        if row["send_error"]:
            extra += f" | {row['send_error'][:60]}"
        print(
            f"  {row['sent_at'] or '—'} | {row['email']} | {row['organization'][:40]} | "
            f"{row['delivery_result'] or '—'}{extra}"
        )


def send_via_brevo_api(recipient: str, mail: dict) -> str:
    import urllib.parse
    import re
    import urllib3.response
    if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
        urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
    if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
        urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

    import sib_api_v3_sdk
    from sib_api_v3_sdk.rest import ApiException

    raw_r = recipient or ''
    unquoted_r = urllib.parse.unquote(raw_r).strip().lower()
    if any(ext in unquoted_r for ext in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '@2x', '@3x', '.resize')):
        raise ValueError(f"Malformed image/asset email skipped: {recipient}")
    match_r = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted_r)
    clean_recipient = match_r.group(0) if match_r else recipient.strip()

    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = mail["api_key"]
    api = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

    sender = mail.get("sender") or {}
    payload: dict = {
        "to": [{"email": clean_recipient}],
        "subject": mail["subject"],
        "html_content": mail.get("html_content"),
    }
    if sender.get("email"):
        payload["sender"] = {"name": sender.get("name", ""), "email": sender["email"]}

    message = sib_api_v3_sdk.SendSmtpEmail(**payload)
    try:
        result = api.send_transac_email(message)
    except ApiException as error:
        raise RuntimeError(f"Brevo API send failed for {recipient}: {error}") from error

    message_id = getattr(result, "message_id", None) or getattr(result, "messageId", None)
    if message_id is None and isinstance(result, dict):
        message_id = result.get("messageId") or result.get("message_id")
    return str(message_id or "").strip()


def send_via_smtp(recipient: str, smtp_cfg: dict, mail: dict) -> None:
    sender = mail["sender"]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = mail["subject"]
    msg["From"] = f"{sender['name']} <{sender['email']}>"
    msg["To"] = recipient
    msg.attach(MIMEText(mail.get("html_content") or "", "html", "utf-8"))

    use_tls = bool(smtp_cfg.get("use_tls", True))
    port = int(smtp_cfg.get("port", 587))
    with smtplib.SMTP(smtp_cfg["host"], port, timeout=60) as server:
        if use_tls:
            server.starttls()
        server.login(smtp_cfg["login"], smtp_cfg["password"])
        server.sendmail(sender["email"], [recipient], msg.as_string())


def run_audit_brevo(conn, config: dict, *, days: int, limit: int) -> dict:
    if (config.get("send_method") or "api").strip().lower() != "api":
        return {"error": "audit_brevo_api_only", "checked": 0}

    transport = brevo_transport_from_config(config)
    rows = fetch_rows_for_brevo_audit(conn, days=days, limit=limit)
    stats = {"checked": 0, "delivered": 0, "failed": 0, "pending": 0, "unknown": 0, "updated": 0}
    api_key = transport["api_key"]

    for row in rows:
        message_id = (row["message_id"] or "").strip()
        if not message_id:
            continue
        stats["checked"] += 1
        try:
            result = audit_brevo_message(api_key, message_id)
        except Exception as exc:
            logger.warning("Brevo audit failed for %s: %s", message_id, exc)
            stats["unknown"] += 1
            continue

        status = result.get("status") or "unknown"
        detail = (result.get("detail") or "").strip()
        if status == "failed":
            stats["failed"] += 1
            record_delivery_failed(conn, row["officer_id"], error_message=detail or "brevo_delivery_failed")
            stats["updated"] += 1
        elif status == "delivered":
            stats["delivered"] += 1
            if row["delivery_result"] != "delivered":
                record_delivery_confirmed(conn, row["officer_id"])
                stats["updated"] += 1
        elif status == "pending":
            stats["pending"] += 1
        else:
            stats["unknown"] += 1

    logger.info("Brevo delivery audit: %s", stats)
    return stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send Brevo emails to india.gov.in officers.")
    parser.add_argument("--config", type=Path, default=DEFAULT_MAIL_CONFIG)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--list", action="store_true", help="Show send queue stats and exit.")
    parser.add_argument("--send-only", action="store_true", help="Send from FIFO queue (default mode).")
    parser.add_argument("--dry-run", action="store_true", help="Preview sends without calling Brevo.")
    parser.add_argument("--test-send", metavar="EMAIL", help="One test email; no DB update.")
    parser.add_argument("--audit-brevo", action="store_true", help="Check Brevo delivery logs for recent sends.")
    parser.add_argument("--audit-days", type=int, default=14)
    parser.add_argument("--audit-limit", type=int, default=200)
    parser.add_argument("--history", type=int, default=15, help="Rows for --list history.")
    return parser.parse_args()


def main() -> int:
    setup_logging()
    args = parse_args()
    config_path = args.config.resolve()

    if not config_path.is_file():
        logger.error("Config not found: %s", config_path)
        logger.error("Copy config/mail_config.example.json to config/mail_config.json")
        return 1

    mail_config = load_config(config_path)
    config = merge_config(mail_config, load_pipeline_config(mail_config))
    db_path = resolve_path(PROJECT_ROOT, config.get("database", str(DEFAULT_DB)))

    if not db_path.is_file():
        logger.error("Database not found: %s — run the scraper first.", db_path)
        return 1

    conn = connect_db(db_path)
    daily_cap = int(config.get("daily_send_limit", 150))
    daily_tz = config.get("daily_limit_timezone", "local")
    start_utc, end_utc = day_window_utc(daily_tz)
    sent_today = count_sent_today(conn, start_utc, end_utc) if daily_cap > 0 else 0

    if args.list:
        log_summary(
            title="Email send status",
            cumulative=cumulative_send_stats(conn, sent_today=sent_today, daily_cap=daily_cap),
        )
        print_send_history(conn, args.history)
        conn.close()
        return 0

    if args.audit_brevo:
        stats = run_audit_brevo(conn, config, days=args.audit_days, limit=args.audit_limit)
        log_summary(
            title="Brevo audit",
            current={k: v for k, v in stats.items() if k != "error"},
            cumulative=cumulative_send_stats(conn, sent_today=sent_today, daily_cap=daily_cap),
        )
        conn.close()
        return 0 if not stats.get("error") else 1

    brevo_cfg = config.get("brevo", {})
    base_mail = resolve_mail_content(brevo_cfg)
    if not base_mail.get("html_content"):
        logger.error("HTML template not found. Check brevo.template_html in mail_config.json")
        conn.close()
        return 1

    if args.test_send:
        sample = conn.execute(
            """
            SELECT f.name AS officer_name, f.designation, f.section_division,
                   COALESCE(o.title, 'Ministry of Education') AS organization
            FROM officers f
            JOIN organizations o ON o.npi_sanitized_id = f.npi_sanitized_id
            WHERE f.email IS NOT NULL AND TRIM(f.email) != ''
            LIMIT 1
            """
        ).fetchone()
        row = dict(sample) if sample else {
            "officer_name": "Sample Officer",
            "designation": "Secretary",
            "section_division": "Sample Department",
            "organization": "Ministry of Education",
        }
        mail = mail_for_row(base_mail, row)
        recipient = args.test_send.strip()
        send_method = (config.get("send_method") or "api").strip().lower()
        try:
            if send_method == "api":
                api_key = (mail.get("api_key") or "").strip()
                if not api_key or api_key.startswith("YOUR_"):
                    raise ValueError("Set brevo.api_key in mail_config.json")
                ensure_brevo_sender_verified(brevo_transport_from_config(config))
                send_via_brevo_api(recipient, mail)
            else:
                send_via_smtp(recipient, config.get("smtp", {}), mail)
        except Exception as exc:
            logger.error("Test send failed: %s", exc)
            conn.close()
            return 2
        logger.info("Test email sent to %s | subject: %s", recipient, mail["subject"])
        conn.close()
        return 0

    emails_per_run = max(1, int(config.get("emails_per_run", 20)))
    try:
        email_send_delay = float(config.get("email_send_delay", DEFAULT_EMAIL_SEND_DELAY))
    except (TypeError, ValueError):
        email_send_delay = float(DEFAULT_EMAIL_SEND_DELAY)

    send_limit, sent_today, daily_cap = send_quota_for_run(
        conn,
        emails_per_run=emails_per_run,
        daily_send_limit=daily_cap,
        daily_limit_timezone=daily_tz,
    )

    baseline_sent = count_sent_emails(conn)
    baseline_ready = count_sendable_officers(conn)

    if send_limit <= 0:
        log_summary(
            title="Daily limit reached",
            cumulative=cumulative_send_stats(conn, sent_today=sent_today, daily_cap=daily_cap),
            footer="No sends this run. Try again tomorrow or raise daily_send_limit in config/pipeline_config.json.",
        )
        conn.close()
        return 0

    queue = fetch_officers_to_send(conn, send_limit)
    if not queue:
        log_summary(
            title="Send queue empty",
            cumulative=cumulative_send_stats(conn, sent_today=sent_today, daily_cap=daily_cap),
            footer="No officer emails waiting. Run the scraper or check officers table.",
        )
        conn.close()
        return 0

    logger.info("Send queue: %s officer email(s) (cap %s this run).", len(queue), send_limit)

    sent = failed = 0
    run_activity: list[dict] = []

    if args.dry_run:
        for row in queue:
            mail = mail_for_row(base_mail, dict(row))
            logger.info(
                "[dry-run] would send to %s | %s | subject: %s",
                row["email"],
                row["organization"][:50],
                mail["subject"],
            )
            sent += 1
            run_activity.append({"email": row["email"], "result": "dry-run", "subject": mail["subject"]})
    else:
        send_method = (config.get("send_method") or "api").strip().lower()
        if send_method == "api":
            api_key = (base_mail.get("api_key") or "").strip()
            if not api_key or api_key.startswith("YOUR_"):
                logger.error("Set brevo.api_key in mail_config.json")
                conn.close()
                return 1
            try:
                ensure_brevo_sender_verified(brevo_transport_from_config(config))
            except ValueError as exc:
                logger.error("%s", exc)
                conn.close()
                return 1
        elif send_method != "smtp":
            logger.error("send_method must be 'api' or 'smtp'")
            conn.close()
            return 1

        for idx, row in enumerate(queue):
            mail = mail_for_row(base_mail, dict(row))
            email = row["email"]
            try:
                message_id = ""
                if send_method == "api":
                    message_id = send_via_brevo_api(email, mail)
                else:
                    send_via_smtp(email, config.get("smtp", {}), mail)
                    message_id = "smtp"
                record_send_accepted(
                    conn,
                    officer_id=row["officer_id"],
                    email=email,
                    organization=row["organization"],
                    officer_name=row["officer_name"],
                    designation=row["designation"],
                    subject=mail["subject"],
                    message_id=message_id,
                )
                sent += 1
                run_activity.append({"email": email, "result": "accepted", "subject": mail["subject"]})
                logger.info(
                    "Accepted by Brevo -> %s | %s | messageId=%s",
                    email,
                    mail["subject"][:70],
                    message_id or "—",
                )
                if email_send_delay > 0 and idx < len(queue) - 1:
                    sleep_between_sends(email_send_delay)
            except Exception as exc:
                failed += 1
                record_send_api_failure(
                    conn,
                    officer_id=row["officer_id"],
                    email=email,
                    organization=row["organization"],
                    officer_name=row["officer_name"],
                    designation=row["designation"],
                    subject=mail["subject"],
                    error_message=str(exc),
                )
                run_activity.append({"email": email, "result": "api_failed", "subject": mail["subject"]})
                logger.error("Failed to send to %s: %s", email, exc)

    sent_today_after = count_sent_today(conn, *day_window_utc(daily_tz)) if daily_cap > 0 else 0
    log_summary(
        title="Send complete" if not args.dry_run else "Dry run complete",
        current={
            "Attempted": len(queue),
            "Sent / accepted": sent,
            "Failed": failed,
            "Remaining in queue": count_sendable_officers(conn),
        },
        cumulative={
            **cumulative_send_stats(conn, sent_today=sent_today_after, daily_cap=daily_cap),
            "New sends this run": count_sent_emails(conn) - baseline_sent,
            "Queue change": baseline_ready - count_sendable_officers(conn),
        },
        footer=(
            f"Run again to send up to {emails_per_run} more."
            if count_sendable_officers(conn) > 0
            else "Send queue empty."
        ),
    )

    conn.close()
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
