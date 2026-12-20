"""Read an Oracle Recruiting verification code from Gmail (IMAP app password from the Workday project)."""
from __future__ import annotations

import email as em
import html
import imaplib
import json
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

EMAIL_CONFIG = Path(__file__).resolve().parents[2] / "email_config729.json"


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
    text = html.unescape("\n".join(out))
    return re.sub(r"<[^>]+>", " ", text)


def find_code(since_ts: float, timeout: int = 180, poll: int = 8, verbose: bool = True) -> str | None:
    """Return the newest 4-8 digit code from an Oracle recruiting email received after since_ts."""
    addr, pw = _creds()
    end = time.time() + timeout
    while time.time() < end:
        try:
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
                    break  # older than our request; newer ones were already checked
                frm, subj, body = (msg["From"] or ""), (msg["Subject"] or ""), _body(msg)
                blob = f"{frm} {subj} {body}".lower()
                if "oracle" not in blob and "verification code" not in blob:
                    continue
                mm = re.search(r"(?:verification code|code)[^0-9]{0,60}(\d{4,8})\b", body, re.I) or re.search(r"\b(\d{6})\b", body)
                if mm:
                    if verbose:
                        print(f"  code email: from={frm[:50]!r} subject={subj[:60]!r} (code length {len(mm.group(1))})", flush=True)
                    m.logout()
                    return mm.group(1)
            m.logout()
        except Exception as e:
            print("  imap:", type(e).__name__, str(e)[:80], flush=True)
        time.sleep(poll)
    return None


if __name__ == "__main__":
    # check: look for any Oracle code email in the last 30 minutes (does not print the code)
    c = find_code(time.time() - 1800, timeout=20)
    print("found" if c else "none found")
