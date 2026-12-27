#!/usr/bin/env python3
"""LinkedIn international employers: guess → Elastic verify → send.

For each person with a company domain, try up to four email formats.
Verify each candidate with Elastic Email; send to the first Valid address.
Named people (not anonymous web scrapes). Resume-safe via linkedin_sent.db.

    python3 send_emails.py --status
    python3 send_emails.py --test-to csgorama@gmail.com
    python3 send_emails.py --limit 50 --no-prompt
    python3 send_emails.py --dry-run --limit 20
"""

from __future__ import annotations

import argparse
import json
import os
import random
import smtplib
import sqlite3
import sys
import time
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

PROJECT_DIR = Path(__file__).resolve().parent
ELASTICMAIL_ROOT = PROJECT_DIR.parent
if str(ELASTICMAIL_ROOT) not in sys.path:
    sys.path.insert(0, str(ELASTICMAIL_ROOT))
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from elastic_verify import (  # noqa: E402
    SENDABLE_VERIFY_RESULTS,
    VerifyQuotaError,
    is_verify_quota_error,
    verify_email_single,
    verify_emails_bulk,
)
from email_guess import (  # noqa: E402
    DEFAULT_FORMATS,
    candidate_emails,
    clean_domain,
    split_name,
)

ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_config(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_path(raw: str, base: Path) -> Path:
    p = Path((raw or "").strip())
    return p if p.is_absolute() else (base / p)


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=60000")
    return conn


def ensure_gcc_email_sent_column(conn: sqlite3.Connection) -> None:
    """GCC campaign flag on employees — ignore prior email_attempts / pool sends."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(employees)")}
    if "gcc_email_sent" not in cols:
        conn.execute("ALTER TABLE employees ADD COLUMN gcc_email_sent TEXT DEFAULT NULL")
        conn.commit()
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_employees_gcc_email_sent "
        "ON employees(gcc_email_sent)"
    )
    conn.commit()


def mark_gcc_email_sent(
    source_conn: sqlite3.Connection,
    employee_id: int,
    email: str,
) -> None:
    """Record this GCC campaign send on the source DB (separate from old campaigns)."""
    source_conn.execute(
        """
        UPDATE employees
        SET gcc_email_sent = ?
        WHERE id = ?
        """,
        ((email or "").strip().lower() or utc_now(), int(employee_id)),
    )
    source_conn.commit()


def init_tracking(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS email_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            employee_name TEXT,
            company_name TEXT,
            company_domain TEXT,
            email TEXT NOT NULL,
            email_format TEXT,
            subject TEXT,
            status TEXT NOT NULL,
            verify_result TEXT,
            error_message TEXT,
            message_id TEXT,
            profile_url TEXT,
            sent_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_li_sent_email ON email_sent(email);
        CREATE INDEX IF NOT EXISTS idx_li_sent_employee ON email_sent(employee_id);
        CREATE INDEX IF NOT EXISTS idx_li_sent_status ON email_sent(status);
        """
    )
    conn.commit()


def already_handled_employees(conn: sqlite3.Connection) -> set[int]:
    """Employees who already got a successful send (or exhausted formats)."""
    rows = conn.execute(
        """
        SELECT DISTINCT employee_id FROM email_sent
        WHERE employee_id IS NOT NULL
          AND status IN ('sent', 'exhausted', 'no_domain', 'bad_name')
        """
    ).fetchall()
    return {int(r[0]) for r in rows if r[0] is not None}


def already_sent_emails(conn: sqlite3.Connection) -> set[str]:
    return {
        (r[0] or "").lower()
        for r in conn.execute(
            "SELECT email FROM email_sent WHERE status = 'sent'"
        ).fetchall()
    }


def record(
    conn: sqlite3.Connection,
    *,
    employee_id,
    employee_name,
    company_name,
    company_domain,
    email,
    email_format,
    subject,
    status,
    verify_result=None,
    error_message=None,
    message_id=None,
    profile_url=None,
) -> None:
    conn.execute(
        """
        INSERT INTO email_sent (
            employee_id, employee_name, company_name, company_domain, email,
            email_format, subject, status, verify_result, error_message,
            message_id, profile_url, sent_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            employee_id,
            employee_name,
            company_name,
            company_domain,
            (email or "").lower(),
            email_format,
            subject,
            status,
            verify_result,
            (error_message or "")[:500] or None,
            message_id,
            profile_url,
            utc_now(),
        ),
    )
    conn.commit()


def load_candidates(
    source_db: Path,
    limit: int | None = None,
    *,
    pending_only: bool = True,
) -> list[dict]:
    """Load people with domains. Ignores prior email_attempts / pool_campaign_sent_at.

    pending_only: skip rows already marked on employees.gcc_email_sent (this GCC run).
    """
    conn = connect(source_db)
    ensure_gcc_email_sent_column(conn)
    sql = """
        SELECT e.id AS employee_id,
               e.employee_name,
               e.job_title,
               e.profile_url,
               e.location,
               e.gcc_email_sent,
               COALESCE(NULLIF(TRIM(c.company_name), ''), e.company_name) AS company_name,
               c.company_domain,
               c.website_raw,
               c.country,
               c.headquarters
        FROM employees e
        JOIN companies c ON c.linkedin_url = e.company_linkedin_url
        WHERE e.employee_name IS NOT NULL AND TRIM(e.employee_name) != ''
          AND (
                (c.company_domain IS NOT NULL AND TRIM(c.company_domain) != '')
             OR (c.website_raw IS NOT NULL AND TRIM(c.website_raw) != '')
          )
    """
    if pending_only:
        sql += """
          AND (e.gcc_email_sent IS NULL OR TRIM(e.gcc_email_sent) = '')
        """
    sql += " ORDER BY e.id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = [dict(r) for r in conn.execute(sql).fetchall()]
    conn.close()
    for r in rows:
        r["domain"] = clean_domain(r.get("company_domain") or r.get("website_raw") or "")
    return rows


def apply_placeholders(text: str, *, first_name: str, company_name: str, hq_country: str = "") -> str:
    first = (first_name or "").strip() or "there"
    if first:
        first = first[0].upper() + first[1:]
    company = (company_name or "").strip() or "your organization"
    hq = (hq_country or "").strip() or "your country"
    return (
        text.replace("{{first_name}}", first)
        .replace("{{company_name}}", company)
        .replace("{Company Name}", company)
        .replace("{{hq_country}}", hq)
    )


class SendQuotaError(RuntimeError):
    """Elastic refused sending (plan / email usage limit)."""


def is_send_quota_error(exc_or_text, status_code=None) -> bool:
    """Reuse verify markers plus common send-limit wording."""
    if is_verify_quota_error(exc_or_text, status_code):
        return True
    text = str(exc_or_text or "").lower()
    return any(
        m in text
        for m in (
            "sending limit",
            "email limit",
            "daily limit",
            "monthly limit",
            "volume limit",
            "over the limit",
        )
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
        msg = f"HTTP {resp.status_code}: {resp.text}"
        if is_send_quota_error(msg, resp.status_code):
            raise SendQuotaError(msg)
        raise RuntimeError(msg)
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


def load_rate_limits(cfg: dict) -> dict:
    raw = cfg.get("rate_limits") or {}
    between = raw.get("between_emails_seconds") or [16, 24]
    if isinstance(between, (int, float)):
        between = [int(between), int(between)]
    milestones = []
    for item in raw.get("milestones") or [{"every": 50, "pause_seconds": [45, 75]}]:
        every = int(item.get("every") or 0)
        pause = item.get("pause_seconds") or [0, 0]
        if isinstance(pause, (int, float)):
            pause = [int(pause), int(pause)]
        if every > 0:
            milestones.append({"every": every, "pause_seconds": [int(pause[0]), int(pause[-1])]})
    return {"between": [int(between[0]), int(between[-1])], "milestones": milestones}


def milestone_pause(count_done: int, milestones: list) -> tuple[int, list[int]] | tuple[None, None]:
    best = None
    for m in milestones:
        if count_done > 0 and count_done % m["every"] == 0:
            best = m
    if not best:
        return None, None
    return best["every"], best["pause_seconds"]


def print_status(source_db: Path, tracking_db: Path) -> None:
    src = connect(source_db)
    ensure_gcc_email_sent_column(src)
    total_people = src.execute(
        """
        SELECT COUNT(*) FROM employees e
        JOIN companies c ON c.linkedin_url = e.company_linkedin_url
        WHERE e.employee_name IS NOT NULL AND TRIM(e.employee_name) != ''
          AND (
                (c.company_domain IS NOT NULL AND TRIM(c.company_domain) != '')
             OR (c.website_raw IS NOT NULL AND TRIM(c.website_raw) != '')
          )
        """
    ).fetchone()[0]
    gcc_sent = src.execute(
        """
        SELECT COUNT(*) FROM employees
        WHERE gcc_email_sent IS NOT NULL AND TRIM(gcc_email_sent) != ''
        """
    ).fetchone()[0]
    # Prior campaign (ignored by this sender)
    prior_attempts = 0
    try:
        prior_attempts = src.execute(
            "SELECT COUNT(*) FROM email_attempts WHERE status = 'sent'"
        ).fetchone()[0]
    except sqlite3.Error:
        prior_attempts = 0
    src.close()

    pending = load_candidates(source_db, pending_only=True)
    with_domain = sum(1 for p in pending if p.get("domain"))
    track = connect(tracking_db)
    init_tracking(track)
    sent = track.execute("SELECT COUNT(*) FROM email_sent WHERE status='sent'").fetchone()[0]
    exhausted = track.execute("SELECT COUNT(*) FROM email_sent WHERE status='exhausted'").fetchone()[0]
    by_fmt = track.execute(
        "SELECT email_format, COUNT(*) FROM email_sent WHERE status='sent' GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    track.close()
    print("LinkedIn international — name-based verify+send")
    print(f"  people with company domain : {total_people}")
    print(f"  pending (gcc_email_sent empty): {with_domain}")
    print(f"  gcc_email_sent (this campaign): {gcc_sent}")
    print(f"  prior email_attempts sent (ignored): {prior_attempts}")
    print(f"  linkedin_sent.db sent         : {sent}")
    print(f"  exhausted (no Valid format)   : {exhausted}")
    if by_fmt:
        print("  sent by format:")
        for fmt, n in by_fmt:
            print(f"    {fmt or '(unknown)':28} {n}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=PROJECT_DIR / "mail_config.json")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--test-to", default=None, help="Send one sample to this inbox")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--skip-verify", action="store_true",
                        help="Dangerous: skip Elastic verify (test only)")
    args = parser.parse_args()

    cfg = load_config(args.config)
    source_db = resolve_path((cfg.get("database") or {}).get("path") or "linkedin_data.db", PROJECT_DIR)
    tracking_db = resolve_path((cfg.get("tracking") or {}).get("path") or "linkedin_sent.db", PROJECT_DIR)
    formats = list(cfg.get("email_formats") or DEFAULT_FORMATS)

    if args.status:
        print_status(source_db, tracking_db)
        return 0

    campaign = cfg.get("campaign") or {}
    ee = cfg.get("elasticemail") or {}
    api_key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or ee.get("api_key") or "").strip()
    sender = ee.get("sender") or {}
    sender_email = (sender.get("email") or "").strip()
    sender_name = (sender.get("name") or "Sandeep Jain").strip()
    reply_to = (sender.get("reply_to") or "").strip() or None
    if not api_key or not sender_email:
        print("Missing elasticemail.api_key or sender.email in mail_config.json")
        return 2

    template_rel = (campaign.get("template_html") or "templates/email_draft.html").strip()
    template_path = resolve_path(template_rel, PROJECT_DIR)
    template_html = template_path.read_text(encoding="utf-8")
    subject_tmpl = (campaign.get("subject") or "India capability for {{company_name}}").strip()
    monitor = (campaign.get("monitor_email") or "").strip() or None
    also_ok = set(campaign.get("also_send_verify_results") or []) | set(SENDABLE_VERIFY_RESULTS)
    rate = load_rate_limits(cfg)
    send_method = (cfg.get("send_method") or "api").strip().lower()

    source = connect(source_db)
    ensure_gcc_email_sent_column(source)

    track = connect(tracking_db)
    init_tracking(track)
    done_employees = already_handled_employees(track)
    sent_emails = already_sent_emails(track)

    # Pending = employees.gcc_email_sent empty; prior email_attempts are ignored.
    people = load_candidates(source_db, pending_only=True)
    people = [p for p in people if int(p["employee_id"]) not in done_employees]
    if args.limit:
        people = people[: int(args.limit)]

    print("=" * 64)
    print(f"LinkedIn name-based send | source={source_db.name}")
    print(f"Formats: {', '.join(formats)}")
    print(f"Candidates this run: {len(people)} | dry_run={args.dry_run}")
    print("Resume via employees.gcc_email_sent (prior email_attempts ignored)")
    print("=" * 64)

    if args.test_to:
        sample = people[0] if people else {
            "employee_name": "Sandeep Jain",
            "company_name": "Example Corp",
            "domain": "example.com",
            "country": "Germany",
        }
        first, _ = split_name(sample.get("employee_name") or "Sandeep Jain")
        body = apply_placeholders(
            template_html,
            first_name=first or "Sandeep",
            company_name=sample.get("company_name") or "Example Corp",
            hq_country=sample.get("country") or "",
        )
        subject = apply_placeholders(
            subject_tmpl,
            first_name=first or "Sandeep",
            company_name=sample.get("company_name") or "Example Corp",
            hq_country=sample.get("country") or "",
        )
        mid = send_via_api(
            api_key, sender_email, sender_name, args.test_to, subject, body,
            bcc_email=None, reply_to=reply_to,
        )
        print(f"Test sent to {args.test_to} | id={mid}")
        track.close()
        source.close()
        return 0

    if not people:
        print("No pending people with domains.")
        track.close()
        source.close()
        return 0

    if not args.no_prompt and not args.dry_run:
        ans = input(f"Send up to {len(people)} people (verify→send)? [y/N] ").strip().lower()
        if ans not in {"y", "yes"}:
            print("Aborted.")
            track.close()
            source.close()
            return 0

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: LinkedIn name-based send",
            f"{len(people)} people | formats={len(formats)} | verify=Elastic",
            tags="hourglass_flowing_sand",
        )

    sent = failed = exhausted = 0
    started = time.time()
    progress_every = int(campaign.get("progress_every") or 100)
    # Stop after this many consecutive quota-like verify/send errors (default 10).
    stop_after = int(campaign.get("stop_after_quota_errors") or 10)
    consecutive_quota = 0
    stop_reason = None

    def note_quota_signal(reason: str) -> bool:
        """Bump streak; return True when we should stop the run."""
        nonlocal consecutive_quota, stop_reason
        consecutive_quota += 1
        print(
            f"[Quota watch] consecutive={consecutive_quota}/{stop_after} | {reason}"
        )
        if consecutive_quota >= stop_after:
            stop_reason = reason
            return True
        return False

    def clear_quota_streak() -> None:
        nonlocal consecutive_quota
        consecutive_quota = 0

    for i, person in enumerate(people, 1):
        if stop_reason:
            break

        emp_id = int(person["employee_id"])
        name = person.get("employee_name") or ""
        company = person.get("company_name") or ""
        domain = person.get("domain") or ""
        first, last = split_name(name)
        profile = person.get("profile_url") or ""
        hq = person.get("country") or person.get("headquarters") or ""

        if not domain:
            record(
                track, employee_id=emp_id, employee_name=name, company_name=company,
                company_domain="", email="", email_format="", subject="",
                status="no_domain", profile_url=profile,
            )
            continue
        if not first:
            record(
                track, employee_id=emp_id, employee_name=name, company_name=company,
                company_domain=domain, email="", email_format="", subject="",
                status="bad_name", profile_url=profile,
            )
            continue

        candidates = candidate_emails(name, domain, formats)
        chosen = None
        chosen_fmt = None
        chosen_verify = None
        person_verify_ok = False  # got at least one conclusive Elastic result

        if args.skip_verify:
            if candidates:
                chosen_fmt, chosen = candidates[0]
                chosen_verify = "Skipped"
                person_verify_ok = True
                clear_quota_streak()
        else:
            # Verify formats in order; first Valid wins.
            emails = [e for _, e in candidates]
            results = {}
            if emails:
                try:
                    results = verify_emails_bulk(
                        api_key, emails, log_fn=lambda m: None,
                    )
                except VerifyQuotaError as exc:
                    # Hard quota from API — stop immediately (do not mark exhausted).
                    stop_reason = f"verify quota: {exc}"
                    print(f"[Stop] Elastic verification quota/limit hit: {exc}")
                    print(
                        f"  Left {name} unmarked so they retry after quota resets."
                    )
                    break
                except Exception as exc:
                    if is_verify_quota_error(exc):
                        stop_reason = f"verify quota: {exc}"
                        print(f"[Stop] Elastic verification quota/limit hit: {exc}")
                        break
                    # Soft failure for this person only — count toward streak.
                    print(f"[Verify] batch error for {name}: {exc}")
                    if note_quota_signal(f"verify batch error: {exc}"):
                        stop_reason = stop_reason or str(exc)
                        break
                    results = {}

                for fmt, email in candidates:
                    if stop_reason:
                        break
                    result = (results.get(email.lower()) or results.get(email) or "").strip()
                    if not result:
                        try:
                            data = verify_email_single(api_key, email)
                            result = (
                                (data or {}).get("Result")
                                or (data or {}).get("result")
                                or "Unknown"
                            )
                            result = str(result).strip() or "Unknown"
                        except VerifyQuotaError as exc:
                            stop_reason = f"verify quota: {exc}"
                            print(f"[Stop] Elastic verification quota/limit hit: {exc}")
                            print(
                                f"  Left {name} unmarked so they retry after quota resets."
                            )
                            break
                        except Exception as exc:
                            if is_verify_quota_error(exc):
                                stop_reason = f"verify quota: {exc}"
                                print(f"[Stop] Elastic verification quota/limit hit: {exc}")
                                break
                            result = f"Error:{type(exc).__name__}"
                            record(
                                track, employee_id=emp_id, employee_name=name,
                                company_name=company, company_domain=domain,
                                email=email, email_format=fmt, subject="",
                                status="verify_error", verify_result=result,
                                error_message=str(exc)[:300], profile_url=profile,
                            )
                            if note_quota_signal(f"verify_error {email}: {exc}"):
                                stop_reason = stop_reason or str(exc)
                                break
                            continue
                    person_verify_ok = True
                    record(
                        track, employee_id=emp_id, employee_name=name,
                        company_name=company, company_domain=domain,
                        email=email, email_format=fmt, subject="",
                        status="verified", verify_result=result, profile_url=profile,
                    )
                    if result in also_ok and email.lower() not in sent_emails:
                        chosen, chosen_fmt, chosen_verify = email, fmt, result
                        break

            if stop_reason:
                break
            if person_verify_ok:
                clear_quota_streak()
            elif emails and note_quota_signal(f"no verify result for {name}"):
                # All formats failed without a hard quota exception — stop after streak.
                break

        if stop_reason:
            break

        if not chosen:
            record(
                track, employee_id=emp_id, employee_name=name, company_name=company,
                company_domain=domain, email="", email_format="", subject="",
                status="exhausted", verify_result="none_valid", profile_url=profile,
            )
            exhausted += 1
            print(f"[{i}/{len(people)}] EXHAUSTED {name} @ {domain}")
            # Normal Invalid/Unknown outcomes are expected — not a quota signal.
            continue

        subject = apply_placeholders(
            subject_tmpl, first_name=first, company_name=company, hq_country=hq,
        )
        body = apply_placeholders(
            template_html, first_name=first, company_name=company, hq_country=hq,
        )

        if args.dry_run:
            print(f"[{i}/{len(people)}] DRY {name} → {chosen} ({chosen_fmt}, {chosen_verify})")
            sent += 1
            clear_quota_streak()
            continue

        try:
            if send_method == "smtp":
                mid = send_via_smtp(
                    cfg.get("smtp") or {}, sender_email, sender_name, chosen,
                    subject, body, bcc_email=monitor, reply_to=reply_to,
                )
            else:
                mid = send_via_api(
                    api_key, sender_email, sender_name, chosen, subject, body,
                    bcc_email=monitor, reply_to=reply_to,
                )
            record(
                track, employee_id=emp_id, employee_name=name, company_name=company,
                company_domain=domain, email=chosen, email_format=chosen_fmt,
                subject=subject, status="sent", verify_result=chosen_verify,
                message_id=str(mid), profile_url=profile,
            )
            mark_gcc_email_sent(source, emp_id, chosen)
            sent_emails.add(chosen.lower())
            sent += 1
            clear_quota_streak()
            print(
                f"[{i}/{len(people)}] OK {name} → {chosen} "
                f"({chosen_fmt}, {chosen_verify}) id={mid}"
            )
        except SendQuotaError as exc:
            stop_reason = f"send quota: {exc}"
            print(f"[Stop] Elastic send quota/limit hit: {exc}")
            print(f"  Left {name} unmarked (not gcc_email_sent) for retry.")
            break
        except Exception as exc:
            if is_send_quota_error(exc):
                stop_reason = f"send quota: {exc}"
                print(f"[Stop] Elastic send quota/limit hit: {exc}")
                break
            record(
                track, employee_id=emp_id, employee_name=name, company_name=company,
                company_domain=domain, email=chosen, email_format=chosen_fmt,
                subject=subject, status="failed", verify_result=chosen_verify,
                error_message=str(exc)[:300], profile_url=profile,
            )
            failed += 1
            print(f"[{i}/{len(people)}] FAIL {name} → {chosen} | {exc}")
            if note_quota_signal(f"send fail: {exc}"):
                stop_reason = stop_reason or str(exc)
                break

        lo, hi = rate["between"]
        time.sleep(random.uniform(lo, hi))
        every, pause = milestone_pause(sent, rate["milestones"])
        if every and pause:
            wait = random.uniform(pause[0], pause[-1])
            print(f"[Rate limit] Reached {sent} (every {every}) - pausing {wait:.0f}s...")
            time.sleep(wait)

        if progress_every and sent and sent % progress_every == 0:
            hours = max((time.time() - started) / 3600, 1e-6)
            msg = f"sent={sent} failed={failed} exhausted={exhausted} | {sent/hours:.0f}/h"
            if not os.environ.get("NTFY_OUTER_WRAP"):
                ntfy_notify(f"LinkedIn send: {sent}", msg, tags="chart_with_upwards_trend")

    hours = max((time.time() - started) / 3600, 1e-6)
    print("=" * 64)
    if stop_reason:
        print(f"STOPPED (quota/limit) | {stop_reason}")
        print(f"Progress | sent={sent} failed={failed} exhausted={exhausted} | {hours:.1f} h")
        print("Re-run the same command after quota resets; pending rows are unchanged.")
    else:
        print(f"Finished | sent={sent} failed={failed} exhausted={exhausted} | {hours:.1f} h")
    print("=" * 64)
    if not os.environ.get("NTFY_OUTER_WRAP"):
        if stop_reason:
            ntfy_notify(
                "Stopped: LinkedIn send (Elastic quota/limit)",
                f"{stop_reason} | sent={sent} exhausted={exhausted}",
                tags="warning",
            )
        else:
            ntfy_notify(
                "Finished: LinkedIn name-based send",
                f"sent={sent} failed={failed} exhausted={exhausted} in {hours:.1f} h",
                tags="white_check_mark",
            )
    track.close()
    source.close()
    return 3 if stop_reason else 0


if __name__ == "__main__":
    raise SystemExit(main())
