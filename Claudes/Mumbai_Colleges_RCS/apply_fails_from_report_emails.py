#!/usr/bin/env python3
"""
Read Colleges RCS report emails from Gmail (last N days), parse record-level
Failed lines, and mark matching campaign_deliveries as failed_sms.

Uses the same Gmail mailbox + app password as LinkedIn_Hiring_Post_Emailer /
LinkedIn_Inbox_Hiring_Emailer (IMAP).

Subject filter (default):
  Colleges RCS Campaign

Email Failed lines look like:
  14:32:01  Some College (9860090620) - Not sent, click to try again

Usage:
  python apply_fails_from_report_emails.py              # dry-run, last 7 days
  python apply_fails_from_report_emails.py --apply      # write DB updates
  python apply_fails_from_report_emails.py --days 7 --apply
  python apply_fails_from_report_emails.py --subject "Colleges RCS Campaign"
"""
from __future__ import annotations

import argparse
import email
import imaplib
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from email.header import decode_header
from email.utils import parsedate_to_datetime
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(SCRIPT_DIR, "mumbai_colleges_tracker.db")
LOG_DIR = os.path.join(SCRIPT_DIR, "logs_and_reports")

_CLAUDES = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _CLAUDES is None:
    raise SystemExit("Claudes root not found")

HIRING_SRC = str(_CLAUDES / "LinkedIn_Hiring_Post_Emailer" / "src")
if HIRING_SRC not in sys.path:
    sys.path.insert(0, HIRING_SRC)

from Zhiring_config import SENDER_EMAIL  # noqa: E402
from Zhiring_utils import _load_app_password  # noqa: E402

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993

DEFAULT_SUBJECT = "Colleges RCS Campaign"
# 14:32:01  College Name (9860090620) - error text
FAIL_LINE_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2}:\d{2})\s+(.+?)\s+\((\d{10,12})\)\s+-\s+(.+?)\s*$"
)
CAMPAIGN_RE = re.compile(r"^Campaign:\s*(.+?)\s*$", re.I | re.M)
MODE_RE = re.compile(r"^Mode:\s*(TEST|LIVE)\s*$", re.I | re.M)


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def message_body_text(msg: email.message.Message) -> str:
    chunks = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype not in ("text/plain", "text/html"):
                continue
            if part.get_content_disposition() == "attachment":
                continue
            raw = part.get_payload(decode=True)
            if raw is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = raw.decode(charset, errors="replace")
            if ctype == "text/html":
                text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
                text = re.sub(r"<[^>]+>", "", text)
            chunks.append(text)
    else:
        raw = msg.get_payload(decode=True)
        if isinstance(raw, bytes):
            charset = msg.get_content_charset() or "utf-8"
            chunks.append(raw.decode(charset, errors="replace"))
        elif isinstance(raw, str):
            chunks.append(raw)
    return "\n".join(chunks)


def fetch_bytes(mail: imaplib.IMAP4_SSL, uid: bytes, what: str) -> bytes | None:
    typ, data = mail.uid("FETCH", uid, what)
    if typ != "OK" or not data:
        return None
    for item in data:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
            return item[1]
    return None


def connect_inbox() -> imaplib.IMAP4_SSL:
    """Same mailbox/app password as LinkedIn_Hiring_Post_Emailer / Inbox Hiring Emailer."""
    password = _load_app_password()
    mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    mail.login(SENDER_EMAIL, password)
    typ, _ = mail.select("INBOX", readonly=True)
    if typ != "OK":
        raise RuntimeError("Could not open INBOX")
    return mail


def parse_failed_section(body: str) -> list[dict]:
    """Extract record-level Failed rows from a report email body."""
    lines = body.splitlines()
    in_failed = False
    rows = []
    for line in lines:
        stripped = line.strip()
        if re.match(r"^Failed\s*:?\s*$", stripped, re.I):
            in_failed = True
            continue
        if in_failed:
            if not stripped:
                # blank line may separate sections; keep going until a new header
                continue
            if re.match(r"^(Sent|Message sent|PDF attached|Run log|Regards|Run total|Remaining)\b", stripped, re.I):
                break
            if stripped.startswith("---"):
                break
            m = FAIL_LINE_RE.match(line)
            if m:
                rows.append({
                    "time": m.group(1),
                    "name": m.group(2).strip(),
                    "phone": m.group(3).strip(),
                    "error": m.group(4).strip(),
                })
    return rows


def normalize_phone_keys(phone: str) -> set[str]:
    digits = re.sub(r"\D", "", phone or "")
    keys = {digits}
    if len(digits) == 12 and digits.startswith("91"):
        keys.add(digits[2:])
    if len(digits) == 10:
        keys.add("91" + digits)
    return {k for k in keys if k}


def phone_match_sql():
    """Match email local/10-digit phones against mobile_formatted variants in DB."""
    return """
        TRIM(mobile_formatted) = ?
        OR TRIM(mobile_formatted) = ?
        OR (LENGTH(TRIM(mobile_formatted)) = 12 AND SUBSTR(TRIM(mobile_formatted), 1, 2) = '91'
            AND SUBSTR(TRIM(mobile_formatted), 3) = ?)
    """


def collect_fails_from_mail(days: int, subject_filter: str) -> list[dict]:
    since = (datetime.now() - timedelta(days=days - 1)).strftime("%d-%b-%Y")
    print(f"[IMAP] Mailbox : {SENDER_EMAIL}")
    print(f"[IMAP] Window  : last {days} day(s) (SINCE {since})")
    print(f"[IMAP] Subject : contains '{subject_filter}'")

    mail = connect_inbox()
    try:
        # Gmail IMAP SUBJECT is exact-ish; pull by date then filter subject locally.
        typ, data = mail.uid("SEARCH", None, f"(SINCE {since})")
        if typ != "OK" or not data or not data[0]:
            print("[IMAP] No messages in date window.")
            return []
        uids = data[0].split()
        print(f"[IMAP] Messages in window: {len(uids)}")

        found = []
        subject_hits = 0
        for uid in uids:
            header_bytes = fetch_bytes(mail, uid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT DATE)])")
            if not header_bytes:
                continue
            header = email.message_from_bytes(header_bytes)
            subject = decode_mime_header(header.get("Subject"))
            if subject_filter.lower() not in subject.lower():
                continue
            subject_hits += 1

            body_bytes = fetch_bytes(mail, uid, "(BODY.PEEK[])")
            if not body_bytes:
                print(f"[IMAP] Could not read body for: {subject}")
                continue
            msg = email.message_from_bytes(body_bytes)
            body = message_body_text(msg)
            campaign_m = CAMPAIGN_RE.search(body)
            campaign = (campaign_m.group(1).strip() if campaign_m else "")
            mode_m = MODE_RE.search(body)
            mode = (mode_m.group(1).upper() if mode_m else "")
            if mode == "TEST":
                print(f"[Skip] TEST report (not applying): {subject}")
                continue

            # Prefer campaign from subject if body missing it
            if not campaign:
                m = re.search(r"Colleges RCS Campaign '([^']+)'", subject)
                if m:
                    campaign = m.group(1).strip()

            fails = parse_failed_section(body)
            date_str = ""
            try:
                date_str = parsedate_to_datetime(msg.get("Date")).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                date_str = ""

            print(f"[Mail] {date_str or '?'} | {subject}")
            print(f"       Campaign={campaign or '?'} | Failed lines={len(fails)}")
            for row in fails:
                found.append({
                    **row,
                    "campaign": campaign,
                    "subject": subject,
                    "email_date": date_str,
                    "uid": uid.decode("ascii", errors="replace"),
                })
        print(f"[IMAP] Subject matches: {subject_hits} | Failed records parsed: {len(found)}")
        return found
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def apply_fails(fails: list[dict], do_apply: bool) -> dict:
    """Mark matching sent_sms (or missing) deliveries as failed_sms."""
    stats = {
        "parsed": len(fails),
        "unique": 0,
        "updated_deliveries": 0,
        "already_failed": 0,
        "no_candidate": 0,
        "no_delivery_inserted": 0,
        "skipped_no_campaign": 0,
    }
    if not fails:
        return stats

    # Dedupe by campaign+phone (keep last error seen)
    unique = {}
    for row in fails:
        campaign = (row.get("campaign") or "").strip()
        phone = (row.get("phone") or "").strip()
        if not campaign:
            stats["skipped_no_campaign"] += 1
            continue
        if not phone:
            continue
        unique[(campaign, phone)] = row
    stats["unique"] = len(unique)

    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        for (campaign, phone), row in sorted(unique.items(), key=lambda x: (x[0][0], x[0][1])):
            error = row.get("error") or "Failed (from report email)"
            # Prefer tagging that this came from email recovery
            if "from report email" not in error.lower():
                error = f"{error} [from report email]"

            keys = list(normalize_phone_keys(phone))
            local10 = next((k for k in keys if len(k) == 10), phone[-10:] if len(phone) >= 10 else phone)
            full12 = next((k for k in keys if len(k) == 12), "91" + local10 if len(local10) == 10 else phone)

            cand = cur.execute(
                f"""
                SELECT id, name, mobile_formatted, status FROM candidates
                WHERE {phone_match_sql()}
                ORDER BY CASE WHEN is_test = 1 THEN 1 ELSE 0 END, id
                LIMIT 1
                """,
                (full12, local10, local10),
            ).fetchone()
            if not cand:
                stats["no_candidate"] += 1
                print(f"  [MISS] No candidate for {phone} / {row.get('name')} ({campaign})")
                continue

            cand_id = cand["id"]
            delivery = cur.execute(
                """
                SELECT id, status, error_message FROM campaign_deliveries
                WHERE candidate_id = ? AND campaign_name = ? AND channel = 'sms'
                """,
                (cand_id, campaign),
            ).fetchone()

            if delivery and delivery["status"] == "failed_sms":
                stats["already_failed"] += 1
                print(f"  [OK] Already failed_sms: {cand['name']} ({cand['mobile_formatted']}) [{campaign}]")
                continue

            action = "UPDATE" if delivery else "INSERT"
            print(
                f"  [{'APPLY' if do_apply else 'DRY'}] {action} failed_sms | "
                f"{cand['name']} ({cand['mobile_formatted']}) | was={delivery['status'] if delivery else 'none'} | {error[:80]}"
            )

            if not do_apply:
                if delivery:
                    stats["updated_deliveries"] += 1
                else:
                    stats["no_delivery_inserted"] += 1
                continue

            if delivery:
                cur.execute(
                    """
                    UPDATE campaign_deliveries
                    SET status = 'failed_sms', error_message = ?, sent_time = NULL
                    WHERE id = ?
                    """,
                    (error, delivery["id"]),
                )
                stats["updated_deliveries"] += 1
            else:
                cur.execute(
                    """
                    INSERT INTO campaign_deliveries
                    (candidate_id, campaign_name, channel, sender_number, status, sent_time, error_message)
                    VALUES (?, ?, 'sms', NULL, 'failed_sms', NULL, ?)
                    """,
                    (cand_id, campaign, error),
                )
                stats["no_delivery_inserted"] += 1

            # Force candidate status to failed even if previously marked sent_sms
            # (email recovery is intentionally correcting false 'sent' marks).
            cur.execute(
                """
                UPDATE candidates
                SET status = 'failed_sms', error_message = ?
                WHERE id = ?
                """,
                (error, cand_id),
            )

        if do_apply:
            conn.commit()
    finally:
        conn.close()
    return stats


def save_extract_log(fails: list[dict], stats: dict) -> str:
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f"email_fails_extract_{time.strftime('%Y%m%d_%H%M%S')}.log")
    with open(path, "w", encoding="utf-8") as f:
        f.write("=== RCS fails extracted from report emails ===\n")
        f.write(f"Mailbox : {SENDER_EMAIL}\n")
        f.write(f"Stats   : {json.dumps(stats)}\n")
        f.write("-" * 60 + "\n")
        for row in fails:
            f.write(
                f"{row.get('email_date', '')}  {row.get('campaign', '')}  "
                f"FAILED  {row.get('name')} ({row.get('phone')}) - {row.get('error')}\n"
            )
    return path


def main():
    parser = argparse.ArgumentParser(description="Apply failed_sms from Colleges RCS report emails")
    parser.add_argument("--days", type=int, default=7, help="Look back this many days (default 7)")
    parser.add_argument(
        "--subject",
        default=DEFAULT_SUBJECT,
        help=f"Subject must contain this text (default: '{DEFAULT_SUBJECT}')",
    )
    parser.add_argument("--apply", action="store_true", help="Write DB updates (default is dry-run)")
    args = parser.parse_args()

    print("=== Apply fails from Colleges RCS report emails ===")
    print(f"DB: {DB_FILE}")
    print(f"Mode: {'APPLY' if args.apply else 'DRY-RUN'}")

    fails = collect_fails_from_mail(args.days, args.subject)
    stats = apply_fails(fails, do_apply=args.apply)
    log_path = save_extract_log(fails, stats)

    print("\n========== Summary ==========")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"  log: {log_path}")
    if not args.apply:
        print("\nDry-run only. Re-run with --apply to update the database.")


if __name__ == "__main__":
    main()
