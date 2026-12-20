#!/usr/bin/env python3
"""Check WhatsApp (Mac app) for new incoming messages in UNARCHIVED chats and email them.

* Reads a copy of the WhatsApp Mac app's local database (ChatStorage.sqlite + ContactsV2.sqlite), read-only.
  WhatsApp itself is never touched: nothing is marked read, no chat is unarchived.
* Archived chats, the Status feed and your own sent messages are ignored.
* Each message in the email: chat, sender name (saved contact name / business or WhatsApp display name),
  phone number when known, time, and the text (media is shown as [Image], [Voice message], ...).
* No new message: one ntfy "no new messages" per period of no_message_ntfy_hours (default 4, minimum 4),
  however often the check runs (hourly or 2-hourly both give 6 per quiet day).

Usage:
  python3 whatsapp_new_message_alert.py                 normal check (first run only sets the starting point)
  python3 whatsapp_new_message_alert.py --since-hours 24  test: report the last 24 h of unarchived messages
  python3 whatsapp_new_message_alert.py --dry-run       print what would be sent; send nothing, keep state
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import smtplib
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
STATE_PATH = ROOT / "data" / "state.json"
LOG_DIR = ROOT / "logs"
APPLE_EPOCH = 978307200            # WhatsApp dates are seconds since 2001-01-01
NTFY_TOLERANCE_MIN = 5             # an hourly run 4 h later may start a few seconds early: still counts as 4 h
MEDIA = {1: "Image", 2: "Video", 3: "Voice message", 4: "Contact card", 5: "Location", 8: "Document",
         11: "GIF", 15: "Sticker", 16: "Live location", 46: "Poll"}
SKIP_TYPES = {6, 10}               # group events / system notices (joined, left, encryption, calls)


def log(msg: str) -> None:
    LOG_DIR.mkdir(exist_ok=True)
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG_DIR / "whatsapp_alerts.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def snapshot() -> Path:
    """Copy the two WhatsApp databases (with their WAL files) to a temp folder: a consistent read-only view."""
    src = Path(os.path.expanduser(CONFIG["whatsapp_container"]))
    if not (src / "ChatStorage.sqlite").exists():
        raise SystemExit(f"WhatsApp database not found in {src} (is the WhatsApp Mac app installed and logged in?)")
    tmp = Path(tempfile.mkdtemp(prefix="wa_alert_"))
    for name in ("ChatStorage.sqlite", "ContactsV2.sqlite"):
        for ext in ("", "-wal", "-shm"):
            f = src / (name + ext)
            if f.exists():
                shutil.copy2(f, tmp / (name + ext))
    return tmp


def phone_from_jid(jid: str | None) -> str:
    """'919860090620@s.whatsapp.net' -> '+919860090620'. Hidden-number IDs (@lid) give ''."""
    if jid and jid.endswith("@s.whatsapp.net"):
        num = jid.split("@")[0].split(":")[0]
        return "+" + num if num.isdigit() else ""
    return ""


class Contacts:
    """WhatsApp's own address-book copy: maps phone JIDs and hidden-number (@lid) IDs to name + phone."""

    def __init__(self, path: Path):
        self.by_jid, self.by_lid = {}, {}
        if not path.exists():
            return
        con = sqlite3.connect(path)
        for jid, lid, full, business, phone in con.execute(
                "SELECT ZWHATSAPPID, ZLID, ZFULLNAME, ZBUSINESSNAME, ZPHONENUMBER FROM ZWAADDRESSBOOKCONTACT"):
            rec = {"name": (full or business or "").strip(), "phone": phone_from_jid(jid) or (phone or "").strip()}
            if jid:
                self.by_jid[jid] = rec
            if lid:
                self.by_lid[lid] = rec
        con.close()

    def lookup(self, jid: str | None) -> dict:
        if not jid:
            return {}
        return self.by_jid.get(jid) or self.by_lid.get(jid) or {}


def who(jid: str | None, contacts: Contacts, push_name: str | None, fallback_name: str | None) -> dict:
    """Best available identity for a sender: saved contact > WhatsApp display/business name > number only."""
    c = contacts.lookup(jid)
    phone = c.get("phone") or phone_from_jid(jid)
    if c.get("name"):
        return {"name": c["name"], "phone": phone, "kind": "contact"}
    name = (push_name or fallback_name or "").strip()
    if name:
        return {"name": name, "phone": phone, "kind": "not a contact" if phone else "business / no number"}
    return {"name": "", "phone": phone, "kind": "not a contact" if phone else "unknown sender (no number shown)"}


def fetch(db: Path, contacts: Contacts, after_pk: int, since_ts: float | None) -> tuple[list[dict], int]:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    max_pk = con.execute("SELECT COALESCE(MAX(Z_PK), 0) FROM ZWAMESSAGE").fetchone()[0]
    where = ["m.ZISFROMME = 0", "s.ZARCHIVED = 0", "COALESCE(s.ZREMOVED, 0) = 0", "COALESCE(s.ZHIDDEN, 0) = 0",
             "s.ZCONTACTJID NOT LIKE '%@broadcast'"]           # Status updates are not chats
    params: list = []
    if since_ts is not None:
        where.append("m.ZMESSAGEDATE >= ?")
        params.append(since_ts - APPLE_EPOCH)
    else:
        where.append("m.Z_PK > ?")
        params.append(after_pk)
    if not CONFIG.get("include_groups", True):
        where.append("s.ZCONTACTJID NOT LIKE '%@g.us'")
    pushnames = dict(con.execute("SELECT ZJID, ZPUSHNAME FROM ZWAPROFILEPUSHNAME").fetchall())
    rows = con.execute(f"""
        SELECT m.Z_PK pk, m.ZMESSAGEDATE d, m.ZMESSAGETYPE t, m.ZTEXT text, m.ZFROMJID from_jid, m.ZPUSHNAME push,
               s.ZCONTACTJID chat_jid, s.ZPARTNERNAME chat_name, s.ZSESSIONTYPE stype,
               g.ZMEMBERJID member_jid, g.ZCONTACTNAME member_name
        FROM ZWAMESSAGE m
        JOIN ZWACHATSESSION s ON s.Z_PK = m.ZCHATSESSION
        LEFT JOIN ZWAGROUPMEMBER g ON g.Z_PK = m.ZGROUPMEMBER
        WHERE {' AND '.join(where)}
        ORDER BY m.ZMESSAGEDATE, m.Z_PK""", params).fetchall()
    con.close()

    out = []
    for r in rows:
        if r["t"] in SKIP_TYPES and not (r["text"] or "").strip():
            continue
        is_group = (r["chat_jid"] or "").endswith("@g.us")
        sender_jid = (r["member_jid"] or r["from_jid"]) if is_group else r["chat_jid"]
        person = who(sender_jid, contacts, r["push"] or pushnames.get(sender_jid),
                     r["member_name"] if is_group else r["chat_name"])
        text = (r["text"] or "").strip()
        label = MEDIA.get(r["t"])
        if label:
            text = f"[{label}]" + (f" {text}" if text else "")
        elif not text:
            text = f"[message type {r['t']} - open WhatsApp to see it]"
        out.append({
            "pk": r["pk"],
            "time": datetime.fromtimestamp((r["d"] or 0) + APPLE_EPOCH),
            "chat": (r["chat_name"] or "").strip() or person["name"] or person["phone"] or "(no name)",
            "is_group": is_group,
            "sender": person,
            "text": text[: int(CONFIG.get("max_text_chars", 2000))],
        })
    return out, max_pk


def sender_line(m: dict) -> str:
    p = m["sender"]
    parts = [p["name"] or "(no name)"]
    parts.append(p["phone"] if p["phone"] else "number not available")
    parts.append(p["kind"])
    return " | ".join(parts)


def build_email(msgs: list[dict]) -> tuple[str, str, str]:
    chats: dict[str, list[dict]] = {}
    for m in msgs:
        chats.setdefault(m["chat"] + (" (group)" if m["is_group"] else ""), []).append(m)
    subject = f"WhatsApp: {len(msgs)} new message(s) in {len(chats)} chat(s)"
    lines, rows = [], []
    for chat, items in chats.items():
        lines.append(f"\n=== {chat} ===")
        rows.append(f"<h3 style='margin:16px 0 4px'>{html.escape(chat)}</h3>")
        for m in items:
            lines.append(f"[{m['time']:%d %b %H:%M}] From: {sender_line(m)}\n  {m['text']}")
            rows.append(f"<p style='margin:4px 0 10px'><b>{m['time']:%d %b %H:%M}</b> &middot; "
                        f"{html.escape(sender_line(m))}<br>{html.escape(m['text']).replace(chr(10), '<br>')}</p>")
    footer = "Archived chats are not included. Sent by whatsapp_new_message_alert.py on the MacBook."
    text = subject + "\n" + "\n".join(lines) + "\n\n" + footer
    body = f"<div style='font-family:Arial,sans-serif;font-size:14px'><h2>{html.escape(subject)}</h2>{''.join(rows)}" \
           f"<p style='color:#888;font-size:12px'>{html.escape(footer)}</p></div>"
    return subject, text, body


def send_email(subject: str, text: str, body_html: str) -> None:
    sender = CONFIG["sender_email"]
    cfg = json.loads(Path(CONFIG["email_config_path"]).read_text(encoding="utf-8-sig"))
    password = str((cfg.get("profiles") or cfg).get(sender, "")).replace(" ", "")
    if not password:
        raise RuntimeError(f"no app password for {sender} in {CONFIG['email_config_path']}")
    msg = MIMEMultipart("alternative")
    msg["From"], msg["To"], msg["Subject"] = sender, CONFIG["recipient_email"], subject
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
        s.starttls()
        s.login(sender, password)
        s.sendmail(sender, [CONFIG["recipient_email"]], msg.as_string())


def send_ntfy(title: str, message: str) -> bool:
    sys.path.insert(0, CONFIG["ntfy_helper_dir"])
    try:
        from ntfy_notify import notify
        return bool(notify(title, message, tags="speech_balloon"))
    except Exception as e:
        log(f"ntfy failed: {e}")
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since-hours", type=float, help="test: report unarchived messages from the last N hours")
    ap.add_argument("--dry-run", action="store_true", help="print only; send nothing and keep the state unchanged")
    a = ap.parse_args()

    state = load_state()
    now = datetime.now()
    tmp = snapshot()
    try:
        contacts = Contacts(tmp / "ContactsV2.sqlite")
        first_run = "last_pk" not in state and a.since_hours is None
        since = (time.time() - a.since_hours * 3600) if a.since_hours is not None else None
        msgs, max_pk = fetch(tmp / "ChatStorage.sqlite", contacts, int(state.get("last_pk", 0)), since)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if first_run:
        state.update(last_pk=max_pk, quiet_since=now.isoformat(timespec="seconds"))
        if not a.dry_run:
            save_state(state)
        log(f"First run: starting point set (message #{max_pk}). Only messages arriving from now on will be reported.")
        return 0

    if msgs:
        subject, text, body = build_email(msgs)
        log(f"{len(msgs)} new message(s) found")
        if a.dry_run:
            print("\n" + text)
        else:
            send_email(subject, text, body)
            log(f"Email sent to {CONFIG['recipient_email']}: {subject}")
            state["quiet_since"] = now.isoformat(timespec="seconds")   # new 4-hour period starts
    else:
        # 2026-12-13 user: no "nothing to report" messages -> the "no new messages" notice is not sent any more
        log("No new messages.")
    if a.since_hours is None and not a.dry_run:
        state["last_pk"] = max(int(state.get("last_pk", 0)), max_pk)
        state["last_check"] = now.isoformat(timespec="seconds")
        save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
