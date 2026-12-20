"""Read a one-time security / verification code from Gmail (any ATS: ADP, UKG, ...).
Same approach as OracleRecruiting/shared/otp.py: IMAP app-password file ATS/email_config729.json;
nothing secret is stored here and the code itself is never printed.
"""
from __future__ import annotations

import email as em
import html
import imaplib
import json
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

EMAIL_CONFIG = Path(__file__).resolve().parents[1] / "email_config729.json"


def _creds() -> tuple[str, str]:
    cfg = json.loads(EMAIL_CONFIG.read_text(encoding="utf8"))
    return next(iter(cfg["profiles"].items()))


def _body(msg) -> str:
    out = []
    for part in msg.walk():
        if part.get_content_type() in ("text/plain", "text/html"):
            try:
                out.append(part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore"))
            except Exception:
                pass
    return re.sub(r"<[^>]+>", " ", html.unescape("\n".join(out)))


def find_code(since_ts: float, sender: str, timeout: int = 180, poll: int = 20, verbose: bool = True,
              skip: set[str] | None = None) -> str | None:
    """Newest 4-8 digit code from an email received after since_ts whose From/Subject matches the
    regex `sender` (e.g. r"adp" or r"ukg|ultipro"). skip: codes already tried (resend case).
    Human pace (AGENTS.md section 3): ONE Gmail login per wait, inbox re-checked every `poll` seconds."""
    addr, pw = _creds()
    end = time.time() + timeout
    m = None
    time.sleep(10)                                  # the email takes a few seconds to arrive anyway
    while time.time() < end:
        try:
            if m is None:
                m = imaplib.IMAP4_SSL("imap.gmail.com")
                m.login(addr, pw)
            m.select("INBOX")
            _, data = m.search(None, "ALL")
            for i in data[0].split()[-15:][::-1]:
                _, raw = m.fetch(i, "(RFC822)")
                msg = em.message_from_bytes(raw[0][1])
                try:
                    ts = parsedate_to_datetime(msg["Date"]).timestamp()
                except Exception:
                    continue
                if ts < since_ts - 30:
                    break
                frm, subj, body = (msg["From"] or ""), (msg["Subject"] or ""), _body(msg)
                if not re.search(sender, f"{frm} {subj}", re.I):
                    continue
                mm = (re.search(r"(?:security|verification|one[- ]time|access)?\s*code[^0-9]{0,80}(\d{4,8})\b", body, re.I)
                      or re.search(r"\b(\d{6})\b", body))
                if mm and mm.group(1) not in (skip or set()):
                    if verbose:
                        print(f"  code email: {subj[:60]!r} from {frm[:45]!r}", flush=True)
                    m.logout()
                    return mm.group(1)
        except Exception as e:
            print("  imap:", type(e).__name__, str(e)[:80], flush=True)
            try:
                m.logout()
            except Exception:
                pass
            m = None                                # reconnect on the next check
        time.sleep(poll)
    if m is not None:
        try:
            m.logout()
        except Exception:
            pass
    return None
