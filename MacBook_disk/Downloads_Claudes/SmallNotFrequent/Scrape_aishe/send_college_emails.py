#!/usr/bin/env python3
"""
Send and validate college outreach emails (Apify + Brevo).

Send phase: FIFO from validated backlog (emails_per_run, daily cap).
Validate phase: Apify check for future runs (validation_per_run) — separate from send.

Commands:
  python send_college_emails.py --list
  python send_college_emails.py --send-only
  python send_college_emails.py --validate-only
  python send_college_emails.py
  python send_college_emails.py --dry-run
  python send_college_emails.py --test-send you@example.com
  python send_college_emails.py --audit-brevo
      Check Brevo logs for recent sends; mark delivery_failed and allow retry.

  python send_college_emails.py --help
"""

from __future__ import annotations

import argparse
import json
import logging
import smtplib
import sqlite3
import sys
import time
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from zoneinfo import ZoneInfo

from college_emails import init_email_tables, migrate_send_tracking_columns
from brevo_mail import (
    audit_brevo_message,
    brevo_transport_from_config,
    ensure_brevo_sender_verified,
)

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = SCRIPT_DIR / "mail_config.json"
DEFAULT_PIPELINE_CONFIG = SCRIPT_DIR / "config" / "pipeline_config.json"
SUBJECT_TEMPLATES_DIR = SCRIPT_DIR / "templates" / "subjects"

# Apify / Million Verifier style statuses considered safe to send.
SENDABLE_STATUSES = ("ok", "valid", "deliverable", "good")
SENDABLE_STATUSES_SQL = ", ".join(f"'{s}'" for s in SENDABLE_STATUSES)

logger = logging.getLogger("send_college_emails")

DEFAULT_EMAIL_SEND_DELAY = 10

DEFAULT_COMPLETE_VOICE_MESSAGE = "AISHE daily send complete."
DEFAULT_STAGE_MESSAGES = {
    "run_start": "Starting AISHE daily send.",
    "send_start": "Starting send phase. {count} emails ready.",
    "send_complete": "Send phase complete. {sent} accepted, {failed} failed.",
    "daily_limit": "Daily send limit reached. Skipping send.",
    "send_queue_empty": "No validated emails ready to send.",
    "validate_start": "Starting validation of {count} emails. Please wait up to three minutes.",
    "validate_complete": "Validation complete. {ok} sendable, {invalid} invalid.",
    "validate_skipped": "Validation skipped this run.",
}


def is_sendable_status(status: str | None) -> bool:
    return (status or "").strip().lower() in SENDABLE_STATUSES


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def resolve_pipeline_config_path(mail_config: dict) -> Path:
    raw = (mail_config.get("pipeline_config_file") or "config/pipeline_config.json").strip()
    return resolve_path(SCRIPT_DIR, raw)


def load_pipeline_config(mail_config: dict | None = None) -> dict:
    """Run limits: send cap, validation cap, delays, daily quota."""
    defaults = {
        "emails_per_run": 50,
        "validation_per_run": 300,
        "email_send_delay": DEFAULT_EMAIL_SEND_DELAY,
        "daily_send_limit": 150,
        "daily_limit_timezone": "local",
        "validation_batch_size": 200,
        "validation_batch_sleep_seconds": 75,
    }
    path = resolve_pipeline_config_path(mail_config or {})
    if path.is_file():
        data = load_config(path)
        defaults.update(data)
        return defaults
    example = SCRIPT_DIR / "config" / "pipeline_config.example.json"
    if example.is_file():
        defaults.update(load_config(example))
    return defaults


def apply_pipeline_to_config(config: dict, pipeline: dict) -> dict:
    """Merge pipeline limits into mail config for one merged settings dict."""
    merged = dict(config)
    for key in (
        "emails_per_run",
        "validation_per_run",
        "email_send_delay",
        "daily_send_limit",
        "daily_limit_timezone",
        "validation_batch_size",
        "validation_batch_sleep_seconds",
    ):
        if key in pipeline:
            merged[key] = pipeline[key]
    return merged


def resolve_path(base: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    return (base / candidate).resolve()


def load_subject_template_line(
    brevo_cfg: dict,
    base: Path,
    *,
    html_file: str = "",
) -> str:
    """First line from templates/subjects/{stem}.subject.txt (placeholders not filled)."""
    explicit = (brevo_cfg.get("subject_template") or "").strip()
    if explicit:
        path = resolve_path(base, explicit)
    else:
        stem = Path((html_file or brevo_cfg.get("template_html") or "placementshub.html").strip()).stem
        path = SUBJECT_TEMPLATES_DIR / f"{stem}.subject.txt"
    if path.is_file():
        raw = path.read_text(encoding="utf-8").strip()
        return raw.splitlines()[0].strip() if raw else ""
    return (brevo_cfg.get("subject") or "").strip()


def render_college_subject(template: str, college_name: str) -> str:
    """Fill {{CollegeName}} and {{RecipientCompany}} in a subject template line."""
    line = (template or "").strip()
    if not line:
        return ""
    college = " ".join((college_name or "").split()).strip()
    if len(college) > 120:
        college = college[:117].rstrip() + "..."
    return (
        line.replace("{{CollegeName}}", college)
        .replace("{{RecipientCompany}}", college)
        .strip()
    )


def load_subject_template_base(
    brevo_cfg: dict,
    base: Path,
    *,
    html_file: str = "",
    college_name: str = "",
) -> str:
    """Load and render templates/subjects/{stem}.subject.txt for one recipient."""
    line = load_subject_template_line(brevo_cfg, base, html_file=html_file)
    return render_college_subject(line, college_name)


def resolve_mail_content(brevo_cfg: dict, base: Path | None = None) -> dict:
    """
    Build outbound subject/body from local template files, inline config, or Brevo template_id.

    Priority: local template_text/template_html files > inline content > Brevo template_id.
    """
    base = base or SCRIPT_DIR
    text = (brevo_cfg.get("text_content") or "").strip()
    html = (brevo_cfg.get("html_content") or "").strip()
    template_id = brevo_cfg.get("template_id")

    text_file = (brevo_cfg.get("template_text") or "").strip()
    html_file = (brevo_cfg.get("template_html") or "").strip()
    if text_file:
        text = resolve_path(base, text_file).read_text(encoding="utf-8").strip()
    if html_file:
        html = resolve_path(base, html_file).read_text(encoding="utf-8").strip()

    subject_template = load_subject_template_line(brevo_cfg, base, html_file=html_file)

    use_brevo_template = bool(template_id) and not text and not html
    if not use_brevo_template:
        template_id = None

    return {
        "subject_template": subject_template,
        "text_content": text,
        "html_content": html,
        "template_id": int(template_id) if template_id else None,
        "params": dict(brevo_cfg.get("params") or {}),
        "sender": dict(brevo_cfg.get("sender") or {}),
        "api_key": brevo_cfg.get("api_key"),
    }


def sleep_between_sends(seconds: float, *, reason: str = "") -> None:
    """Pause between outbound emails; visible on terminal and in logs."""
    if seconds <= 0:
        return
    wait_display = int(seconds) if float(seconds).is_integer() else round(seconds, 1)
    suffix = f" ({reason})" if reason else ""
    print(f"Sleeping for {wait_display} seconds{suffix}...", flush=True)
    logger.info("Sleeping for %s seconds%s", wait_display, suffix)
    time.sleep(seconds)


def mail_with_subject(mail: dict, subject: str) -> dict:
    out = dict(mail)
    out["subject"] = subject
    return out


def mail_content_ready(content: dict) -> bool:
    if content.get("template_id"):
        return True
    return bool(content.get("html_content") or content.get("text_content"))


def setup_zeroclone_imports(zeroclone_dir: Path) -> None:
    root = str(zeroclone_dir.resolve())
    if root not in sys.path:
        sys.path.insert(0, root)


def connect_db(db_path: Path, *, timeout: float = 60.0) -> sqlite3.Connection:
    """Open SQLite with WAL and a long busy wait (safe if send + validate run together)."""
    conn = sqlite3.connect(db_path, timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
    return conn


def db_commit(conn: sqlite3.Connection, *, retries: int = 12, delay: float = 0.5) -> None:
    """Commit with retries when another script holds the database lock."""
    for attempt in range(retries):
        try:
            conn.commit()
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == retries - 1:
                raise
            wait = delay * (attempt + 1)
            logger.warning(
                "Database busy (another script writing?) — retry commit in %.1fs...",
                wait,
            )
            time.sleep(wait)


def db_execute(
    conn: sqlite3.Connection,
    sql: str,
    params: tuple | list = (),
    *,
    retries: int = 12,
    delay: float = 0.5,
):
    """Execute with retries when the database is temporarily locked."""
    for attempt in range(retries):
        try:
            return conn.execute(sql, params)
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == retries - 1:
                raise
            wait = delay * (attempt + 1)
            logger.warning(
                "Database busy (another script writing?) — retry in %.1fs...",
                wait,
            )
            time.sleep(wait)
    return None


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def resolve_timezone(tz_name: str):
    if (tz_name or "local").strip().lower() == "local":
        return datetime.now().astimezone().tzinfo
    return ZoneInfo(tz_name)


def day_window_utc(tz_name: str) -> tuple[str, str]:
    """Inclusive UTC ISO bounds for the current calendar day in ``tz_name``."""
    tz = resolve_timezone(tz_name)
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    return (
        start.astimezone(timezone.utc).isoformat(),
        end.astimezone(timezone.utc).isoformat(),
    )


def count_sent_today(conn: sqlite3.Connection, tz_name: str) -> int:
    start_utc, end_utc = day_window_utc(tz_name)
    return conn.execute(
        """
        SELECT COUNT(*) FROM college_generic_emails
        WHERE is_sent = 1
          AND sent_at >= ?
          AND sent_at <= ?
        """,
        (start_utc, end_utc),
    ).fetchone()[0]


def send_quota_for_run(
    conn: sqlite3.Connection,
    *,
    emails_per_run: int,
    daily_send_limit: int,
    daily_limit_timezone: str,
) -> tuple[int, int, int]:
    """
    Returns (send_limit_this_run, sent_today, daily_send_limit).

    ``send_limit_this_run`` is 0 when the daily cap is already reached.
    """
    if daily_send_limit <= 0:
        return emails_per_run, 0, 0

    sent_today = count_sent_today(conn, daily_limit_timezone)
    remaining_today = max(0, daily_send_limit - sent_today)
    send_limit = min(emails_per_run, remaining_today)
    return send_limit, sent_today, daily_send_limit


def print_run_send_activity(records: list[dict]) -> None:
    """Emails sent or attempted in the current execution only."""
    print()
    print(f"Send activity (this run: {len(records)}):")
    if not records:
        print("  (none)")
        return
    for rec in records:
        when = rec.get("sent_at") or rec.get("at") or "unknown time"
        result = rec.get("delivery_result") or rec.get("result") or "unknown"
        email = rec.get("email") or "—"
        role = rec.get("role") or "—"
        mid = rec.get("message_id") or ""
        err = rec.get("send_error") or ""
        extra = f" | {mid}" if mid else ""
        if err:
            extra += f" | {err[:80]}"
        print(f"  {when} | {email} ({role}) | {result}{extra}")


def print_database_summary(
    conn: sqlite3.Connection,
    *,
    sent_rows: int = 20,
    daily_send_limit: int = 0,
    daily_limit_timezone: str = "local",
    show_recent_sends: bool = False,
) -> None:
    total = conn.execute("SELECT COUNT(*) FROM college_generic_emails").fetchone()[0]
    sent = conn.execute(
        "SELECT COUNT(*) FROM college_generic_emails WHERE is_sent = 1"
    ).fetchone()[0]
    api_failed = conn.execute(
        """
        SELECT COUNT(*) FROM college_generic_emails
        WHERE is_sent = 0 AND delivery_result = 'api_failed'
        """
    ).fetchone()[0]
    delivery_failed = conn.execute(
        """
        SELECT COUNT(*) FROM college_generic_emails
        WHERE delivery_result = 'delivery_failed'
        """
    ).fetchone()[0]
    pending_accepted = conn.execute(
        """
        SELECT COUNT(*) FROM college_generic_emails
        WHERE is_sent = 1 AND delivery_result = 'accepted'
        """
    ).fetchone()[0]
    validated = conn.execute(
        "SELECT COUNT(*) FROM college_generic_emails WHERE validation_result IS NOT NULL"
    ).fetchone()[0]
    unvalidated = total - validated
    ready = conn.execute(
        f"""
        SELECT COUNT(*) FROM college_generic_emails
        WHERE is_sent = 0
          AND lower(trim(validation_result)) IN ({SENDABLE_STATUSES_SQL})
        """
    ).fetchone()[0]

    print(f"Total in database:   {total}")
    print(f"Sent (all time):     {sent}")
    print(f"Ready to send:       {ready}  (validated, waiting in FIFO queue)")
    print(f"API failures:        {api_failed}  (recorded, will retry)")
    print(f"Delivery failures:   {delivery_failed}  (Brevo rejected after accept)")
    print(f"Awaiting Brevo logs: {pending_accepted}  (accepted, not yet confirmed delivered)")
    print(f"Validated:           {validated}")
    print(f"Not validated yet:   {unvalidated}")
    if daily_send_limit > 0:
        sent_today = count_sent_today(conn, daily_limit_timezone)
        remaining = max(0, daily_send_limit - sent_today)
        print(f"Sent today:          {sent_today} / {daily_send_limit} daily limit")
        print(f"Remaining today:     {remaining}")
    print()
    print("Validation breakdown:")
    for row in conn.execute(
        """
        SELECT COALESCE(validation_result, '(not validated)') AS status, COUNT(*) AS n
        FROM college_generic_emails
        GROUP BY COALESCE(validation_result, '(not validated)')
        ORDER BY n DESC
        LIMIT 15
        """
    ):
        print(f"  {row['status']}: {row['n']}")
    print()
    if not show_recent_sends:
        return
    sent_list = conn.execute(
        """
        SELECT email, role, sent_at, delivery_result, message_id, send_error
        FROM college_generic_emails
        WHERE is_sent = 1 OR delivery_result IN ('api_failed', 'delivery_failed')
        ORDER BY COALESCE(sent_at, updated_at) DESC, id DESC
        LIMIT ?
        """,
        (sent_rows,),
    ).fetchall()
    print(f"Send history (most recent {sent_rows}):")
    if not sent_list:
        print("  (none yet)")
    else:
        for row in sent_list:
            when = row[2] or "unknown time"
            result = row[3] or "unknown"
            mid = row[4] or ""
            err = row[5] or ""
            extra = f" | {mid}" if mid else ""
            if err:
                extra += f" | {err[:80]}"
            print(f"  {when} | {row[0]} ({row[1]}) | {result}{extra}")


def fetch_ready_to_send(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    """Oldest validated, sendable, unsent emails first (FIFO by id)."""
    return conn.execute(
        f"""
        SELECT cge.id, cge.email, cge.role, cge.aishe_code,
               COALESCE(c.name, '') AS college_name
        FROM college_generic_emails cge
        LEFT JOIN colleges c ON c.aishe_code = cge.aishe_code
        WHERE cge.is_sent = 0
          AND lower(trim(cge.validation_result)) IN ({SENDABLE_STATUSES_SQL})
        ORDER BY cge.id
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def fetch_unvalidated_unsent(
    conn: sqlite3.Connection, limit: int
) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, email, role, aishe_code
        FROM college_generic_emails
        WHERE is_sent = 0
          AND validation_result IS NULL
        ORDER BY id
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def update_validation_results(
    conn: sqlite3.Connection,
    results_by_email: dict,
    summarize_result,
) -> tuple[int, int]:
    validated_at = now_iso()
    ok = invalid = 0
    for email_key, item in results_by_email.items():
        status, _reason = summarize_result(item)
        status_text = str(status or "unknown").strip() or "unknown"
        cur = db_execute(
            conn,
            """
            UPDATE college_generic_emails
            SET validation_result = ?,
                validated_at = ?,
                updated_at = ?
            WHERE lower(email) = ?
              AND validation_result IS NULL
            """,
            (status_text, validated_at, validated_at, email_key),
        )
        if cur.rowcount:
            if is_sendable_status(status_text):
                ok += 1
            else:
                invalid += 1
    db_commit(conn)
    return ok, invalid


def voice_enabled(config: dict) -> bool:
    return bool(config.get("pipeline_complete_voice", True))


def stage_voice_enabled(config: dict) -> bool:
    if "pipeline_stage_voice" in config:
        return bool(config.get("pipeline_stage_voice"))
    return voice_enabled(config)


def stage_message(config: dict, key: str, **kwargs: object) -> str:
    overrides = config.get("pipeline_stage_messages") or {}
    template = str(overrides.get(key) or DEFAULT_STAGE_MESSAGES.get(key) or "").strip()
    if not template:
        return ""
    try:
        return template.format(**kwargs)
    except (KeyError, ValueError):
        return template


def notify_stage(
    config: dict,
    key: str,
    *,
    beep: bool = True,
    **kwargs: object,
) -> None:
    """Short beep + optional spoken message for an intermediate pipeline stage."""
    if not stage_voice_enabled(config):
        return
    from notify_utils import speak_message, stage_beep

    message = stage_message(config, key, **kwargs)
    if beep:
        stage_beep()
    if message:
        speak_message(message)


def notify_run_complete(config: dict) -> None:
    """Long beep + optional spoken message when a send/validate run finishes."""
    from notify_utils import pipeline_complete_beep, speak_message

    pipeline_complete_beep()
    if voice_enabled(config):
        message = (
            config.get("pipeline_complete_voice_message") or DEFAULT_COMPLETE_VOICE_MESSAGE
        ).strip()
        if message:
            speak_message(message)


def announce_apify_wait(count: int) -> None:
    print(
        f"\nValidating {count} email(s) via Apify - please wait up to 3 minutes.\n"
        "No keyboard input is required. The script is still running...\n",
        flush=True,
    )


def announce_apify_batch_wait(batch_number: int, total_batches: int, count: int) -> None:
    print(
        f"\nBatch {batch_number}/{total_batches}: validating {count} email(s) via Apify.\n"
        "Please wait — this usually takes 1–3 minutes. No input required.\n",
        flush=True,
    )


def announce_apify_saving(batch_number: int, total_batches: int, count: int) -> None:
    print(
        f"\nBatch {batch_number}/{total_batches}: Apify finished for {count} email(s).\n"
        "Downloading results and saving to database — please wait...\n",
        flush=True,
    )
    logger.info(
        "Batch %s/%s: Apify finished — downloading and saving %s result(s)...",
        batch_number,
        total_batches,
        count,
    )


def validate_with_apify(
    emails: list[str],
    *,
    provider_config: Path,
    batch_size: int,
    batch_number: int | None = None,
    total_batches: int | None = None,
) -> dict:
    from validate_emails import (
        ApifyApiError,
        ApifyClient,
        extract_result_email,
        get_provider_settings,
        load_config as load_apify_config,
        parse_permission_level,
        validate_batches,
    )

    if not emails:
        return {}

    config = load_apify_config(str(provider_config))
    provider = get_provider_settings(config)
    permission_level = parse_permission_level(
        config.get("defaults", {}).get("force_permission_level")
    )
    client = ApifyClient(provider["token"])

    def on_actor_finished(apify_batch: int, apify_total: int, count: int) -> None:
        bn = batch_number if batch_number is not None else apify_batch
        tb = total_batches if total_batches is not None else apify_total
        announce_apify_saving(bn, tb, count)

    def merge_dataset_items(batch: list[str], items: list, results_by_email: dict) -> None:
        for item in items:
            result_email = extract_result_email(item)
            if result_email:
                results_by_email[result_email.lower()] = item
        if not any(extract_result_email(item) for item in items):
            for email, item in zip(batch, items):
                results_by_email[email.lower()] = item

    if len(emails) <= batch_size:
        batch = emails
        bn = batch_number or 1
        tb = total_batches or 1
        try:
            run = client.actor(provider["actor_id"]).call(
                run_input={provider["input_key"]: batch},
                force_permission_level=permission_level,
            )
        except ApifyApiError as error:
            raise RuntimeError(f"Apify validation failed: {error}") from error

        on_actor_finished(bn, tb, len(batch))
        dataset_id = run["defaultDatasetId"]
        items = list(client.dataset(dataset_id).iterate_items())
        results_by_email: dict = {}
        merge_dataset_items(batch, items, results_by_email)
        return results_by_email

    try:
        results_by_email, _, completed, err = validate_batches(
            client=client,
            actor_id=provider["actor_id"],
            input_key=provider["input_key"],
            emails=emails,
            batch_size=batch_size,
            permission_level=permission_level,
            existing_results={},
            on_actor_finished=on_actor_finished,
        )
    except ApifyApiError as error:
        raise RuntimeError(f"Apify validation failed: {error}") from error

    if not completed and err:
        logger.warning("Apify returned partial results: %s", err)
    return results_by_email


def validate_and_store_per_batch(
    conn: sqlite3.Connection,
    emails: list[str],
    *,
    provider_config: Path,
    batch_size: int,
    summarize_result,
    batch_sleep_seconds: float | None = None,
) -> tuple[int, int, bool, str]:
    """
    Validate via Apify in batches of ``batch_size`` and commit each batch to the DB
    before starting the next (max loss on interrupt = one batch).
    """
    from validate_emails import BATCH_SLEEP_SECONDS

    if batch_sleep_seconds is None:
        batch_sleep_seconds = float(BATCH_SLEEP_SECONDS) + 15

    if not emails:
        return 0, 0, True, ""

    total_ok = 0
    total_invalid = 0
    total_batches = (len(emails) + batch_size - 1) // batch_size
    completed = True
    err = ""

    for batch_number in range(total_batches):
        start = batch_number * batch_size
        chunk = emails[start : start + batch_size]
        batch_num = batch_number + 1
        logger.info(
            "Running batch %s/%s (%s emails)...",
            batch_num,
            total_batches,
            len(chunk),
        )
        announce_apify_batch_wait(batch_num, total_batches, len(chunk))
        try:
            results = validate_with_apify(
                chunk,
                provider_config=provider_config,
                batch_size=batch_size,
                batch_number=batch_num,
                total_batches=total_batches,
            )
        except RuntimeError as exc:
            return total_ok, total_invalid, False, str(exc)

        ok, invalid = update_validation_results(conn, results, summarize_result)
        total_ok += ok
        total_invalid += invalid
        logger.info(
            "Batch %s/%s stored — sendable +%s | invalid/other +%s",
            batch_number + 1,
            total_batches,
            ok,
            invalid,
        )

        if len(results) < len(chunk):
            completed = False
            err = "partial Apify results"
            break

        if batch_number + 1 < total_batches and batch_sleep_seconds > 0:
            logger.info(
                "Sleeping %ss before next batch (rate-limit spacing)...",
                batch_sleep_seconds,
            )
            time.sleep(batch_sleep_seconds)

    return total_ok, total_invalid, completed, err


def send_via_brevo_api(
    recipient: str,
    mail: dict,
    *,
    row: sqlite3.Row | None = None,
) -> str:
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

    params = dict(mail.get("params") or {})
    if row is not None:
        params.setdefault("ROLE", str(row["role"] or ""))
        params.setdefault("EMAIL", str(row["email"] or ""))
        params.setdefault("AISHE_CODE", str(row["aishe_code"] or ""))

    sender = mail.get("sender") or {}
    payload: dict = {"to": [{"email": clean_recipient}]}
    if sender.get("email"):
        payload["sender"] = {"name": sender.get("name", ""), "email": sender["email"]}
    if mail.get("subject"):
        payload["subject"] = mail["subject"]
    if mail.get("template_id"):
        payload["template_id"] = mail["template_id"]
        if params:
            payload["params"] = params
    else:
        payload["html_content"] = mail.get("html_content")
        payload["text_content"] = mail.get("text_content")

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

    text = mail.get("text_content") or ""
    html = mail.get("html_content") or ""
    if text:
        msg.attach(MIMEText(text, "plain", "utf-8"))
    if html:
        msg.attach(MIMEText(html, "html", "utf-8"))

    use_tls = bool(smtp_cfg.get("use_tls", True))
    port = int(smtp_cfg.get("port", 587))
    with smtplib.SMTP(smtp_cfg["host"], port, timeout=60) as server:
        if use_tls:
            server.starttls()
        server.login(smtp_cfg["login"], smtp_cfg["password"])
        server.sendmail(sender["email"], [recipient], msg.as_string())


def record_send_accepted(
    conn: sqlite3.Connection,
    row_id: int,
    *,
    message_id: str,
) -> None:
    """Brevo API accepted the send; delivery may still fail asynchronously."""
    sent_at = now_iso()
    db_execute(
        conn,
        """
        UPDATE college_generic_emails
        SET is_sent = 1,
            sent_at = ?,
            delivery_result = 'accepted',
            message_id = ?,
            send_error = NULL,
            updated_at = ?
        WHERE id = ?
        """,
        (sent_at, message_id or None, sent_at, row_id),
    )


def record_send_api_failure(
    conn: sqlite3.Connection,
    row_id: int,
    *,
    error_message: str,
) -> None:
    """Immediate Brevo API error — not marked sent so FIFO will retry."""
    updated_at = now_iso()
    db_execute(
        conn,
        """
        UPDATE college_generic_emails
        SET is_sent = 0,
            sent_at = NULL,
            delivery_result = 'api_failed',
            send_error = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (error_message[:500], updated_at, row_id),
    )


def record_delivery_confirmed(conn: sqlite3.Connection, row_id: int) -> None:
    updated_at = now_iso()
    conn.execute(
        """
        UPDATE college_generic_emails
        SET delivery_result = 'delivered',
            send_error = NULL,
            updated_at = ?
        WHERE id = ?
        """,
        (updated_at, row_id),
    )


def record_delivery_failed(
    conn: sqlite3.Connection,
    row_id: int,
    *,
    error_message: str,
) -> None:
    """Brevo rejected after API accept — clear is_sent so email can be retried."""
    updated_at = now_iso()
    conn.execute(
        """
        UPDATE college_generic_emails
        SET is_sent = 0,
            sent_at = NULL,
            delivery_result = 'delivery_failed',
            send_error = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (error_message[:500], updated_at, row_id),
    )


def fetch_rows_for_brevo_audit(
    conn: sqlite3.Connection,
    *,
    days: int = 14,
    limit: int = 200,
) -> list[sqlite3.Row]:
    from datetime import timedelta

    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(days, 1))).strftime("%Y-%m-%d")
    return conn.execute(
        """
        SELECT id, email, role, message_id, delivery_result, sent_at
        FROM college_generic_emails
        WHERE message_id IS NOT NULL
          AND TRIM(message_id) != ''
          AND delivery_result IN ('accepted', 'success')
          AND (sent_at IS NULL OR substr(sent_at, 1, 10) >= ?)
        ORDER BY sent_at DESC
        LIMIT ?
        """,
        (cutoff, max(limit, 1)),
    ).fetchall()


def run_audit_brevo_deliveries(
    conn: sqlite3.Connection,
    config: dict,
    *,
    days: int = 14,
    limit: int = 200,
    dry_run: bool = False,
) -> dict:
    if (config.get("send_method") or "api").strip().lower() != "api":
        return {"error": "audit_brevo_api_only", "checked": 0}

    try:
        transport = brevo_transport_from_config(config)
    except ValueError as exc:
        return {"error": str(exc), "checked": 0}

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

        brevo_status = result.get("status") or "unknown"
        detail = (result.get("detail") or "").strip()
        email = row["email"]

        if brevo_status == "failed":
            stats["failed"] += 1
            logger.error(
                "Brevo delivery FAILED -> %s | messageId=%s | %s",
                email,
                message_id,
                detail or "blocked/error",
            )
            if not dry_run:
                record_delivery_failed(conn, row["id"], error_message=detail or "brevo_delivery_failed")
                db_commit(conn)
                stats["updated"] += 1
        elif brevo_status == "delivered":
            stats["delivered"] += 1
            logger.info("Brevo delivery OK -> %s | messageId=%s", email, message_id)
            if not dry_run and row["delivery_result"] != "delivered":
                record_delivery_confirmed(conn, row["id"])
                db_commit(conn)
                stats["updated"] += 1
        elif brevo_status == "pending":
            stats["pending"] += 1
            logger.info("Brevo delivery pending -> %s | messageId=%s", email, message_id)
        else:
            stats["unknown"] += 1

    logger.info("Brevo delivery audit: %s", stats)
    return stats


def list_brevo_templates(brevo_cfg: dict) -> None:
    import urllib.error
    import urllib.request

    api_key = (brevo_cfg.get("api_key") or "").strip()
    if not api_key or api_key.startswith("YOUR_"):
        raise ValueError("Set brevo.api_key in mail_config.json first.")

    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/templates?limit=100&sort=desc",
        headers={"api-key": api_key, "accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")
        raise RuntimeError(f"Brevo API error {error.code}: {body}") from error

    templates = data.get("templates") or []
    print(f"Brevo transactional templates ({data.get('count', len(templates))} total):")
    if not templates:
        print("  (none - create one under Campaigns > Templates > Transactional)")
        return
    for template in templates:
        print(
            f"  id={template.get('id')} | active={template.get('isActive')} | "
            f"name={template.get('name')!r} | subject={template.get('subject')!r}"
        )


COMMAND_HELP = """
Examples (run from the Scrape_aishe folder):

  python send_college_emails.py --list
      Show counts, daily quota, and recently sent emails.

  python send_college_emails.py --send-only
      Send up to emails_per_run from validated backlog (FIFO). See config/pipeline_config.json.

  python send_college_emails.py --validate-only
      Validate up to validation_per_run new emails via Apify. See config/pipeline_config.json.

  python send_college_emails.py
      Send phase, then validate phase (normal daily run).

  python send_college_emails.py --dry-run
      Preview send + validate queues without Apify or Brevo.

  python send_college_emails.py --test-send you@example.com
      One test email via Brevo template (no DB, no Apify).

  python send_college_emails.py --list-templates
      Show Brevo transactional template IDs.
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Send college emails (Brevo) and validate new ones (Apify).",
        epilog=COMMAND_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="SQLite database (for --list when mail_config.json is missing).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Print sent email stats and recent sends from the database, then exit.",
    )
    parser.add_argument(
        "--list-templates",
        action="store_true",
        help="List Brevo transactional template IDs (uses brevo.api_key from config).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--send-only",
        action="store_true",
        help="Send from validated FIFO backlog only (skip validation phase).",
    )
    mode.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate new emails via Apify only (skip send phase).",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview send and validate queues; no Apify or Brevo calls.",
    )
    parser.add_argument(
        "--test-send",
        metavar="EMAIL",
        help="Send one test email via Brevo (no Apify validation, no DB update).",
    )
    parser.add_argument(
        "--sent-rows",
        type=int,
        default=20,
        help="How many sent emails to list with --list (default: 20).",
    )
    audit = parser.add_argument(
        "--audit-brevo",
        action="store_true",
        help="Poll Brevo delivery logs for recent sends; update delivery_failed rows.",
    )
    parser.add_argument(
        "--audit-days",
        type=int,
        default=14,
        help="With --audit-brevo: look back this many days (default: 14).",
    )
    parser.add_argument(
        "--audit-limit",
        type=int,
        default=200,
        help="With --audit-brevo: max messageIds to check (default: 200).",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args()
    config_path = args.config.resolve()

    if args.list:
        if args.db is not None:
            db_path = args.db.resolve()
        elif config_path.is_file():
            config = load_config(config_path)
            db_path = resolve_path(SCRIPT_DIR, config.get("database", "aishe_colleges.db"))
        else:
            db_path = (SCRIPT_DIR / "aishe_colleges.db").resolve()
        if not db_path.is_file():
            logger.error("Database not found: %s", db_path)
            return 1
        conn = connect_db(db_path)
        migrate_send_tracking_columns(conn)
        db_commit(conn)
        daily_limit = 0
        daily_tz = "local"
        if config_path.is_file():
            cfg = load_config(config_path)
            pipeline = load_pipeline_config(cfg)
            daily_limit = int(pipeline.get("daily_send_limit", 0))
            daily_tz = pipeline.get("daily_limit_timezone", "local")
        print_database_summary(
            conn,
            sent_rows=args.sent_rows,
            daily_send_limit=daily_limit,
            daily_limit_timezone=daily_tz,
            show_recent_sends=True,
        )
        conn.close()
        return 0

    if args.audit_brevo:
        if not config_path.is_file():
            logger.error("Config not found: %s", config_path)
            return 1
        config = load_config(config_path)
        db_path = resolve_path(SCRIPT_DIR, config.get("database", "aishe_colleges.db"))
        if not db_path.is_file():
            logger.error("Database not found: %s", db_path)
            return 1
        conn = connect_db(db_path)
        migrate_send_tracking_columns(conn)
        db_commit(conn)
        stats = run_audit_brevo_deliveries(
            conn,
            config,
            days=args.audit_days,
            limit=args.audit_limit,
        )
        print_database_summary(conn, sent_rows=args.sent_rows)
        conn.close()
        return 0 if not stats.get("error") else 1

    if args.list_templates:
        if not config_path.is_file():
            logger.error("Config not found: %s", config_path)
            return 1
        config = load_config(config_path)
        try:
            list_brevo_templates(config.get("brevo", {}))
        except (ValueError, RuntimeError) as error:
            logger.error("%s", error)
            return 1
        return 0

    if args.test_send:
        if not config_path.is_file():
            logger.error("Config not found: %s", config_path)
            return 1
        config = load_config(config_path)
        brevo_cfg = config.get("brevo", {})
        smtp_cfg = config.get("smtp", {})
        recipient = args.test_send.strip()
        send_method = (config.get("send_method") or "api").strip().lower()
        try:
            mail = resolve_mail_content(brevo_cfg, SCRIPT_DIR)
            if not mail_content_ready(mail):
                logger.error(
                    "Set brevo.template_text/template_html or brevo.template_id in %s",
                    config_path.name,
                )
                return 1
            db_path = resolve_path(SCRIPT_DIR, config.get("database", "aishe_colleges.db"))
            college_name = "Sample College"
            if db_path.is_file():
                test_conn = connect_db(db_path)
                sample = test_conn.execute(
                    "SELECT name FROM colleges WHERE trim(name) != '' LIMIT 1"
                ).fetchone()
                test_conn.close()
                if sample and sample[0]:
                    college_name = sample[0]
            mail = mail_with_subject(
                mail,
                load_subject_template_base(brevo_cfg, SCRIPT_DIR, college_name=college_name),
            )
            if send_method == "api":
                api_key = (mail.get("api_key") or "").strip()
                if not api_key or api_key.startswith("YOUR_"):
                    logger.error("Set brevo.api_key in %s", config_path.name)
                    return 1
                send_via_brevo_api(recipient, mail)
            elif send_method == "smtp":
                if not smtp_cfg.get("login") or str(smtp_cfg.get("password", "")).startswith("YOUR_"):
                    logger.error("Set smtp.login and smtp.password in %s", config_path.name)
                    return 1
                send_via_smtp(recipient, smtp_cfg, mail)
            else:
                logger.error("send_method must be 'api' or 'smtp', got %r", send_method)
                return 1
        except Exception as error:
            logger.error("Test send failed: %s", error)
            return 2
        logger.info("Test email sent to %s (validation skipped, not recorded in DB).", recipient)
        return 0

    if not config_path.is_file():
        example = SCRIPT_DIR / "mail_config.example.json"
        logger.error("Config not found: %s", config_path)
        logger.error("Copy %s to %s and fill in your keys.", example.name, config_path.name)
        return 1

    config = load_config(config_path)
    pipeline = load_pipeline_config(config)
    config = apply_pipeline_to_config(config, pipeline)
    db_path = resolve_path(SCRIPT_DIR, config.get("database", "aishe_colleges.db"))
    if not db_path.is_file():
        logger.error("Database not found: %s", db_path)
        return 1

    conn = connect_db(db_path)
    migrate_send_tracking_columns(conn)
    db_commit(conn)

    emails_per_run = int(config.get("emails_per_run", 50))
    if emails_per_run < 1:
        logger.error("emails_per_run must be at least 1 (config/pipeline_config.json).")
        return 1

    try:
        email_send_delay = float(config.get("email_send_delay", DEFAULT_EMAIL_SEND_DELAY))
    except (TypeError, ValueError):
        email_send_delay = float(DEFAULT_EMAIL_SEND_DELAY)
    if email_send_delay < 0:
        email_send_delay = 0.0

    daily_send_limit = int(config.get("daily_send_limit", 150))
    daily_limit_timezone = config.get("daily_limit_timezone", "local")

    zeroclone_dir = resolve_path(SCRIPT_DIR, config["zeroclone_dir"])
    provider_config = resolve_path(SCRIPT_DIR, config["apify_provider_config"])
    validation_batch_size = int(config.get("validation_batch_size", 200))
    validation_batch_sleep_seconds = float(config.get("validation_batch_sleep_seconds", 75))
    validation_per_run = int(config.get("validation_per_run", 300))
    logger.info(
        "Pipeline limits (config/pipeline_config.json): send up to %s, validate up to %s per run.",
        emails_per_run,
        validation_per_run,
    )
    run_send = not args.validate_only
    run_validate = not args.send_only

    if args.send_only:
        logger.info("Mode: SEND ONLY (FIFO validated backlog, no Apify)")
    elif args.validate_only:
        logger.info("Mode: VALIDATE ONLY (Apify for future runs, no sending)")
    elif args.dry_run:
        logger.info("Mode: DRY RUN (preview only)")
    else:
        logger.info("Mode: SEND then VALIDATE (normal daily run)")

    if not args.dry_run:
        notify_stage(config, "run_start")

    setup_zeroclone_imports(zeroclone_dir)
    from validate_emails import summarize_result

    send_limit, sent_today, daily_cap = send_quota_for_run(
        conn,
        emails_per_run=emails_per_run,
        daily_send_limit=daily_send_limit,
        daily_limit_timezone=daily_limit_timezone,
    )
    if daily_cap > 0:
        remaining_today = max(0, daily_cap - sent_today)
        logger.info(
            "Daily send quota: %s sent today, %s remaining (limit %s).",
            sent_today,
            remaining_today,
            daily_cap,
        )

    if send_limit <= 0:
        logger.info(
            "Daily send limit reached (%s/%s). Skipping send; validation may still run.",
            sent_today,
            daily_cap,
        )
        if run_send and not args.dry_run:
            notify_stage(config, "daily_limit")
        ready = []
    elif run_send:
        ready = fetch_ready_to_send(conn, send_limit)
        if ready:
            logger.info(
                "Send queue: %s validated email(s) ready (cap %s per run, FIFO).",
                len(ready),
                send_limit,
            )
            if len(ready) < send_limit:
                logger.info(
                    "Sending all %s available (fewer than cap of %s).",
                    len(ready),
                    send_limit,
                )
            if not args.dry_run:
                notify_stage(config, "send_start", count=len(ready))
        else:
            logger.info(
                "Send queue empty - no validated emails waiting. "
                "Validation builds backlog for future runs."
            )
            if not args.dry_run:
                notify_stage(config, "send_queue_empty")
    else:
        ready = []
        logger.info("Send phase skipped (--validate-only).")

    sent = failed = 0
    run_send_activity: list[dict] = []
    if run_send and ready and send_limit > 0:
        if args.dry_run:
            brevo_cfg = config.get("brevo", {})
            mail = resolve_mail_content(brevo_cfg, SCRIPT_DIR)
            for row in ready:
                subject = render_college_subject(
                    mail.get("subject_template", ""),
                    row["college_name"],
                )
                logger.info(
                    "[dry-run] would send to %s (%s) | subject: %s",
                    row["email"],
                    row["role"],
                    subject,
                )
                run_send_activity.append(
                    {
                        "email": row["email"],
                        "role": row["role"],
                        "sent_at": now_iso(),
                        "delivery_result": "dry-run",
                        "message_id": "",
                        "send_error": "",
                    }
                )
        else:
            send_method = (config.get("send_method") or "api").strip().lower()
            brevo_cfg = config.get("brevo", {})
            smtp_cfg = config.get("smtp", {})
            mail = resolve_mail_content(brevo_cfg, SCRIPT_DIR)

            if send_method == "api":
                api_key = (mail.get("api_key") or "").strip()
                if not api_key or api_key.startswith("YOUR_"):
                    logger.error("Set brevo.api_key in %s", config_path.name)
                    conn.close()
                    return 1
                if not mail_content_ready(mail):
                    logger.error(
                        "Set brevo.template_text/template_html (or template_id) in %s",
                        config_path.name,
                    )
                    conn.close()
                    return 1
                try:
                    transport = brevo_transport_from_config(config)
                    ensure_brevo_sender_verified(transport)
                    logger.info(
                        "Brevo sender verified: %s (API accept != delivered; use --audit-brevo to confirm)",
                        transport["sender_email"],
                    )
                except ValueError as exc:
                    logger.error("%s", exc)
                    conn.close()
                    return 1
            elif send_method == "smtp":
                if not smtp_cfg.get("login") or str(smtp_cfg.get("password", "")).startswith("YOUR_"):
                    logger.error("Set smtp.login and smtp.password in %s", config_path.name)
                    conn.close()
                    return 1
                if not mail_content_ready(mail):
                    logger.error(
                        "Set brevo.template_text/template_html in %s",
                        config_path.name,
                    )
                    conn.close()
                    return 1
            else:
                logger.error("send_method must be 'api' or 'smtp', got %r", send_method)
                conn.close()
                return 1

            if brevo_cfg.get("template_text") or brevo_cfg.get("template_html"):
                logger.info("Using local email template from templates/")

            for idx, row in enumerate(ready):
                email = row["email"]
                subject = render_college_subject(
                    mail.get("subject_template", ""),
                    row["college_name"],
                )
                row_mail = mail_with_subject(mail, subject)
                try:
                    message_id = ""
                    if send_method == "api":
                        message_id = send_via_brevo_api(email, row_mail, row=row)
                        record_send_accepted(conn, row["id"], message_id=message_id)
                    else:
                        send_via_smtp(email, smtp_cfg, row_mail)
                        record_send_accepted(conn, row["id"], message_id="smtp")
                    db_commit(conn)
                    sent += 1
                    accepted_at = now_iso()
                    run_send_activity.append(
                        {
                            "email": email,
                            "role": row["role"],
                            "sent_at": accepted_at,
                            "delivery_result": "accepted",
                            "message_id": message_id or "",
                            "send_error": "",
                        }
                    )
                    if send_method == "api":
                        logger.info(
                            "Accepted by Brevo -> %s (%s) | %s | messageId=%s",
                            email,
                            row["role"],
                            subject,
                            message_id or "—",
                        )
                    else:
                        logger.info("Sent via SMTP -> %s (%s)", email, row["role"])
                    if email_send_delay > 0 and idx < len(ready) - 1:
                        sleep_between_sends(email_send_delay)
                except Exception as error:
                    failed += 1
                    record_send_api_failure(conn, row["id"], error_message=str(error))
                    db_commit(conn)
                    run_send_activity.append(
                        {
                            "email": email,
                            "role": row["role"],
                            "sent_at": now_iso(),
                            "delivery_result": "api_failed",
                            "message_id": "",
                            "send_error": str(error),
                        }
                    )
                    logger.error("Failed to send to %s: %s", email, error)

            logger.info("Send phase complete: %s sent, %s failed.", sent, failed)
            notify_stage(
                config,
                "send_complete",
                sent=sent,
                failed=failed,
            )
    elif run_send and args.dry_run and send_limit > 0:
        logger.info("[dry-run] send phase: nothing in validated backlog.")

    if run_validate and validation_per_run > 0:
        to_validate_rows = fetch_unvalidated_unsent(conn, validation_per_run)
        to_validate = [row["email"] for row in to_validate_rows]
        if to_validate:
            if args.dry_run:
                logger.info(
                    "[dry-run] would validate %s email(s) for future send queue",
                    len(to_validate),
                )
            else:
                announce_apify_wait(len(to_validate))
                notify_stage(config, "validate_start", count=len(to_validate))
                logger.info(
                    "Validation phase: checking %s new email(s) via Apify "
                    "(results stored for future runs, FIFO send queue).",
                    len(to_validate),
                )
                ok, invalid, _completed, _err = validate_and_store_per_batch(
                    conn,
                    to_validate,
                    provider_config=provider_config,
                    batch_size=validation_batch_size,
                    summarize_result=summarize_result,
                    batch_sleep_seconds=validation_batch_sleep_seconds,
                )
                logger.info(
                    "Validation stored: %s sendable, %s invalid/other "
                    "(available on the next run, oldest first).",
                    ok,
                    invalid,
                )
                notify_stage(
                    config,
                    "validate_complete",
                    ok=ok,
                    invalid=invalid,
                )
        else:
            logger.info("No unvalidated emails left to check.")
    elif run_validate:
        logger.info("validation_per_run is 0 - skipping validation this run.")
        if not args.dry_run:
            notify_stage(config, "validate_skipped")
    else:
        logger.info("Validate phase skipped (--send-only).")

    print_database_summary(
        conn,
        daily_send_limit=daily_cap,
        daily_limit_timezone=daily_limit_timezone,
    )
    print_run_send_activity(run_send_activity)
    conn.close()
    if not args.dry_run:
        notify_run_complete(config)
    if failed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
