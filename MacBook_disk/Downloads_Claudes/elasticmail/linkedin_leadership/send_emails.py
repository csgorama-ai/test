#!/usr/bin/env python3
"""Send GCC outreach to people in leadership.db (verify 4 formats → send Valid).

Reads guessed emails already stored by find_leaders.py. Elastic-verifies each
format in order; sends to the first Valid. Resume via people.gcc_email_sent
and data/leadership_sent.db.

    python3 send_emails.py --status
    python3 send_emails.py --test-to csgorama@gmail.com
    python3 send_emails.py --limit 50 --no-prompt
    python3 send_emails.py --no-prompt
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
LI_INTL = ELASTICMAIL_ROOT / "linkedin_international"
for p in (str(LI_INTL), str(ELASTICMAIL_ROOT), str(PROJECT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from elastic_verify import (  # noqa: E402
    SENDABLE_VERIFY_RESULTS,
    VerifyQuotaError,
    is_verify_quota_error,
    verify_email_single,
    verify_emails_bulk,
)
from email_guess import split_name  # noqa: E402

ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

DEFAULT_FORMAT_COLS = [
    ("firstname.lastname", "email_firstname_lastname"),
    ("firstname", "email_firstname"),
    ("firstinitial.lastname", "email_firstinitial_lastname"),
    ("firstnamelastname", "email_firstnamelastname"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_config(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_path(raw: str, base: Path) -> Path:
    p = Path((raw or "").strip())
    return p if p.is_absolute() else (base / p)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=60000")
    return conn


def ensure_gcc_column(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(people)")}
    if "gcc_email_sent" not in cols:
        conn.execute("ALTER TABLE people ADD COLUMN gcc_email_sent TEXT DEFAULT NULL")
        conn.commit()
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_people_gcc_email_sent ON people(gcc_email_sent)"
    )
    conn.commit()


def init_tracking(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS email_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id INTEGER,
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
        CREATE INDEX IF NOT EXISTS idx_ls_sent_email ON email_sent(email);
        CREATE INDEX IF NOT EXISTS idx_ls_sent_person ON email_sent(person_id);
        CREATE INDEX IF NOT EXISTS idx_ls_sent_status ON email_sent(status);
        """
    )
    conn.commit()


def record(conn, **kw) -> None:
    conn.execute(
        """
        INSERT INTO email_sent (
            person_id, employee_name, company_name, company_domain, email,
            email_format, subject, status, verify_result, error_message,
            message_id, profile_url, sent_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            kw.get("person_id"),
            kw.get("employee_name"),
            kw.get("company_name"),
            kw.get("company_domain"),
            (kw.get("email") or "").lower(),
            kw.get("email_format"),
            kw.get("subject"),
            kw["status"],
            kw.get("verify_result"),
            (kw.get("error_message") or "")[:500] or None,
            kw.get("message_id"),
            kw.get("profile_url"),
            utc_now(),
        ),
    )
    conn.commit()


def mark_sent(source: sqlite3.Connection, person_id: int, email: str) -> None:
    source.execute(
        "UPDATE people SET gcc_email_sent = ? WHERE id = ?",
        ((email or "").strip().lower() or utc_now(), int(person_id)),
    )
    source.commit()


def load_pending(source_db: Path, limit: int | None = None) -> list[dict]:
    conn = connect(source_db)
    ensure_gcc_column(conn)
    sql = """
        SELECT * FROM people
        WHERE person_name IS NOT NULL AND TRIM(person_name) != ''
          AND company_domain IS NOT NULL AND TRIM(company_domain) != ''
          AND (gcc_email_sent IS NULL OR TRIM(gcc_email_sent) = '')
        ORDER BY id
    """
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = [dict(r) for r in conn.execute(sql).fetchall()]
    conn.close()
    return rows


def candidates_from_row(row: dict, format_cols: list) -> list[tuple[str, str]]:
    out = []
    seen = set()
    for fmt, col in format_cols:
        email = (row.get(col) or "").strip().lower()
        if not email or "@" not in email or email in seen:
            continue
        seen.add(email)
        out.append((fmt, email))
    return out


def apply_placeholders(text: str, *, first_name: str, company_name: str) -> str:
    first = (first_name or "").strip() or "there"
    if first:
        first = first[0].upper() + first[1:]
    company = (company_name or "").strip() or "your organization"
    return (
        text.replace("{{first_name}}", first)
        .replace("{{company_name}}", company)
        .replace("{Company Name}", company)
    )


class SendQuotaError(RuntimeError):
    pass


def is_send_quota_error(exc_or_text, status_code=None) -> bool:
    if is_verify_quota_error(exc_or_text, status_code):
        return True
    text = str(exc_or_text or "").lower()
    return any(
        m in text
        for m in (
            "sending limit", "email limit", "daily limit",
            "monthly limit", "volume limit", "over the limit",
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
            milestones.append(
                {"every": every, "pause_seconds": [int(pause[0]), int(pause[-1])]}
            )
    return {"between": [int(between[0]), int(between[-1])], "milestones": milestones}


def milestone_pause(count_done: int, milestones: list):
    best = None
    for m in milestones:
        if count_done > 0 and count_done % m["every"] == 0:
            best = m
    if not best:
        return None, None
    return best["every"], best["pause_seconds"]


def print_status(source_db: Path, tracking_db: Path) -> None:
    src = connect(source_db)
    ensure_gcc_column(src)
    total = src.execute("SELECT COUNT(*) FROM people").fetchone()[0]
    pending = src.execute(
        """
        SELECT COUNT(*) FROM people
        WHERE (gcc_email_sent IS NULL OR TRIM(gcc_email_sent) = '')
          AND person_name IS NOT NULL AND TRIM(person_name) != ''
          AND company_domain IS NOT NULL AND TRIM(company_domain) != ''
        """
    ).fetchone()[0]
    gcc = src.execute(
        "SELECT COUNT(*) FROM people WHERE gcc_email_sent IS NOT NULL AND TRIM(gcc_email_sent) != ''"
    ).fetchone()[0]
    src.close()
    track = connect(tracking_db)
    init_tracking(track)
    sent = track.execute("SELECT COUNT(*) FROM email_sent WHERE status='sent'").fetchone()[0]
    exhausted = track.execute(
        "SELECT COUNT(*) FROM email_sent WHERE status='exhausted'"
    ).fetchone()[0]
    track.close()
    print("LinkedIn leadership send — verify formats → send Valid")
    print(f"  people in leadership.db : {total}")
    print(f"  pending (gcc empty)     : {pending}")
    print(f"  gcc_email_sent          : {gcc}")
    print(f"  tracking sent           : {sent}")
    print(f"  exhausted (no Valid)    : {exhausted}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=PROJECT_DIR / "mail_config.json")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--test-to", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--skip-verify", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    source_db = resolve_path(
        (cfg.get("database") or {}).get("path") or "data/leadership.db", PROJECT_DIR
    )
    tracking_db = resolve_path(
        (cfg.get("tracking") or {}).get("path") or "data/leadership_sent.db", PROJECT_DIR
    )
    format_cols = [
        tuple(x) for x in (cfg.get("email_format_columns") or DEFAULT_FORMAT_COLS)
    ]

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
        print("Missing elasticemail.api_key or sender.email")
        return 2

    template_path = resolve_path(
        (campaign.get("template_html") or "templates/email_draft.html").strip(),
        PROJECT_DIR,
    )
    template_html = template_path.read_text(encoding="utf-8")
    subject_tmpl = (
        campaign.get("subject") or "India delivery & technology capability for {{company_name}}"
    ).strip()
    monitor = (campaign.get("monitor_email") or "").strip() or None
    also_ok = set(campaign.get("also_send_verify_results") or []) | set(
        SENDABLE_VERIFY_RESULTS
    )
    rate = load_rate_limits(cfg)
    stop_after = int(campaign.get("stop_after_quota_errors") or 10)

    source = connect(source_db)
    ensure_gcc_column(source)
    track = connect(tracking_db)
    init_tracking(track)

    people = load_pending(source_db, limit=args.limit)
    print("=" * 64)
    print(f"Leadership send | source={source_db.name} | pending={len(people)}")
    print(f"Formats: {[f for f, _ in format_cols]}")
    print("=" * 64)

    if args.test_to:
        sample = people[0] if people else {
            "person_name": "Sandeep Jain",
            "company_name": "Example Corp",
        }
        first, _ = split_name(sample.get("person_name") or "Sandeep Jain")
        body = apply_placeholders(
            template_html,
            first_name=first or "Sandeep",
            company_name=sample.get("company_name") or "Example Corp",
        )
        subject = apply_placeholders(
            subject_tmpl,
            first_name=first or "Sandeep",
            company_name=sample.get("company_name") or "Example Corp",
        )
        mid = send_via_api(
            api_key, sender_email, sender_name, args.test_to, subject, body,
            reply_to=reply_to,
        )
        print(f"Test sent to {args.test_to} | id={mid}")
        track.close()
        source.close()
        return 0

    if not people:
        print("No pending people.")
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
            "Started: Leadership name-based send",
            f"{len(people)} people | verify=Elastic",
            tags="hourglass_flowing_sand",
        )

    sent = failed = exhausted = 0
    consecutive_quota = 0
    stop_reason = None
    started = time.time()
    progress_every = int(campaign.get("progress_every") or 100)
    sent_emails: set[str] = set()

    def note_quota(reason: str) -> bool:
        nonlocal consecutive_quota, stop_reason
        consecutive_quota += 1
        print(f"[Quota watch] {consecutive_quota}/{stop_after} | {reason}")
        if consecutive_quota >= stop_after:
            stop_reason = reason
            return True
        return False

    for i, person in enumerate(people, 1):
        if stop_reason:
            break
        pid = int(person["id"])
        name = person.get("person_name") or ""
        company = person.get("company_name") or ""
        domain = person.get("company_domain") or ""
        profile = person.get("profile_url") or ""
        first, _ = split_name(name)
        cands = candidates_from_row(person, format_cols)

        if not first or not cands:
            record(
                track, person_id=pid, employee_name=name, company_name=company,
                company_domain=domain, email="", email_format="", subject="",
                status="bad_name" if not first else "no_email", profile_url=profile,
            )
            continue

        chosen = chosen_fmt = chosen_verify = None
        if args.skip_verify:
            chosen_fmt, chosen = cands[0]
            chosen_verify = "Skipped"
            consecutive_quota = 0
        else:
            emails = [e for _, e in cands]
            results = {}
            try:
                results = verify_emails_bulk(api_key, emails, log_fn=lambda m: None)
                consecutive_quota = 0
            except VerifyQuotaError as exc:
                stop_reason = f"verify quota: {exc}"
                print(f"[Stop] Elastic verify quota: {exc}")
                break
            except Exception as exc:
                if is_verify_quota_error(exc):
                    stop_reason = f"verify quota: {exc}"
                    print(f"[Stop] Elastic verify quota: {exc}")
                    break
                if note_quota(f"verify batch: {exc}"):
                    break
                results = {}

            for fmt, email in cands:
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
                        print(f"[Stop] Elastic verify quota: {exc}")
                        break
                    except Exception as exc:
                        if is_verify_quota_error(exc):
                            stop_reason = f"verify quota: {exc}"
                            break
                        record(
                            track, person_id=pid, employee_name=name,
                            company_name=company, company_domain=domain,
                            email=email, email_format=fmt, subject="",
                            status="verify_error", verify_result=str(exc)[:80],
                            error_message=str(exc)[:300], profile_url=profile,
                        )
                        if note_quota(f"verify_error {email}"):
                            break
                        continue
                record(
                    track, person_id=pid, employee_name=name, company_name=company,
                    company_domain=domain, email=email, email_format=fmt, subject="",
                    status="verified", verify_result=result, profile_url=profile,
                )
                if result in also_ok and email not in sent_emails:
                    chosen, chosen_fmt, chosen_verify = email, fmt, result
                    consecutive_quota = 0
                    break

        if stop_reason:
            break
        if not chosen:
            record(
                track, person_id=pid, employee_name=name, company_name=company,
                company_domain=domain, email="", email_format="", subject="",
                status="exhausted", verify_result="none_valid", profile_url=profile,
            )
            exhausted += 1
            print(f"[{i}/{len(people)}] EXHAUSTED {name} @ {domain}")
            continue

        subject = apply_placeholders(subject_tmpl, first_name=first, company_name=company)
        body = apply_placeholders(template_html, first_name=first, company_name=company)

        if args.dry_run:
            print(
                f"[{i}/{len(people)}] DRY {name} → {chosen} "
                f"({chosen_fmt}, {chosen_verify})"
            )
            sent += 1
            continue

        try:
            mid = send_via_api(
                api_key, sender_email, sender_name, chosen, subject, body,
                bcc_email=monitor, reply_to=reply_to,
            )
            record(
                track, person_id=pid, employee_name=name, company_name=company,
                company_domain=domain, email=chosen, email_format=chosen_fmt,
                subject=subject, status="sent", verify_result=chosen_verify,
                message_id=str(mid), profile_url=profile,
            )
            mark_sent(source, pid, chosen)
            sent_emails.add(chosen)
            sent += 1
            consecutive_quota = 0
            print(
                f"[{i}/{len(people)}] OK {name} → {chosen} "
                f"({chosen_fmt}, {chosen_verify}) id={mid}"
            )
        except SendQuotaError as exc:
            stop_reason = f"send quota: {exc}"
            print(f"[Stop] Elastic send quota: {exc}")
            break
        except Exception as exc:
            if is_send_quota_error(exc):
                stop_reason = f"send quota: {exc}"
                print(f"[Stop] Elastic send quota: {exc}")
                break
            record(
                track, person_id=pid, employee_name=name, company_name=company,
                company_domain=domain, email=chosen, email_format=chosen_fmt,
                subject=subject, status="failed", verify_result=chosen_verify,
                error_message=str(exc)[:300], profile_url=profile,
            )
            failed += 1
            print(f"[{i}/{len(people)}] FAIL {name} → {chosen} | {exc}")
            if note_quota(f"send fail: {exc}"):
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
                ntfy_notify(f"Leadership send: {sent}", msg, tags="chart_with_upwards_trend")

    hours = max((time.time() - started) / 3600, 1e-6)
    print("=" * 64)
    if stop_reason:
        print(f"STOPPED | {stop_reason}")
    print(f"Finished | sent={sent} failed={failed} exhausted={exhausted} | {hours:.1f} h")
    print("=" * 64)
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: Leadership send" if not stop_reason else "Stopped: Leadership send",
            f"sent={sent} failed={failed} exhausted={exhausted}",
            tags="white_check_mark" if not stop_reason else "warning",
        )
    track.close()
    source.close()
    return 3 if stop_reason else 0


if __name__ == "__main__":
    raise SystemExit(main())
