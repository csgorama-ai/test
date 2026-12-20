"""Read-only Gmail check (ATS account, app-password file ATS/email_config729.json).
Uses Gmail's own search (X-GM-RAW), so only matching emails are downloaded.
Prints sender, date, subject and a short excerpt around the matching words.
Usage: python3 check_inbox.py [days=10] ["gmail search words"]"""
from __future__ import annotations

import email as em
import imaplib
import re
import sys
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.otp import _body, _creds  # noqa: E402

DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
TERMS = sys.argv[2] if len(sys.argv) > 2 else (
    'incomplete OR "not complete" OR "unable to proceed" OR "cannot proceed" OR "complete your profile" '
    'OR "complete your application" OR "finish your application" OR "missing information" OR "action required"')
EXCERPT = re.compile(r"incomplete|not complete|unable to proceed|cannot proceed|complete your|finish your|missing|"
                     r"action required", re.I)


def hdr(v) -> str:
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def main() -> int:
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(addr, pw)
    m.select('"[Gmail]/All Mail"', readonly=True)
    query = f'newer_than:{DAYS}d ({TERMS}) -"verification code" -"security code"'
    _, data = m.search(None, "X-GM-RAW", '"' + query.replace('"', '\\"') + '"')
    ids = data[0].split()
    print(f"{len(ids)} matching email(s) in the last {DAYS} days ({addr})")
    for i in ids[::-1][:30]:
        _, raw = m.fetch(i, "(BODY.PEEK[])")
        msg = em.message_from_bytes(raw[0][1])
        subj, frm = hdr(msg["Subject"]), hdr(msg["From"])
        body = re.sub(r"\s+", " ", _body(msg))
        k = EXCERPT.search(body)
        ex = body[max(0, k.start() - 250): k.end() + 300] if k else body[:400]
        try:
            when = parsedate_to_datetime(msg["Date"]).astimezone().strftime("%d %b %H:%M")
        except Exception:
            when = msg["Date"]
        print(f"\n--- {when} | {frm[:70]}\nSUBJECT: {subj[:160]}\n...{ex}...")
    m.logout()
    return 0


if __name__ == "__main__":
    sys.exit(main())
