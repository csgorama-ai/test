"""Read a SuccessFactors one-time passcode from Gmail (IMAP app password from ..\\ATS). Never prints the code."""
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


def _creds():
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
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape("\n".join(out))))


CODE_RX = re.compile(r"(?:passcode|one[- ]time password|verification code|security code|code)\s*(?:is|:)?\s*[:\-]?\s*([A-Za-z0-9]{4,10})\b", re.I)


def find_passcode(since_ts: float, timeout: int = 180, poll: int = 8, verbose: bool = True) -> str | None:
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
                    break
                frm, subj, body = msg["From"] or "", msg["Subject"] or "", _body(msg)
                if not re.search(r"passcode|one[- ]time password", f"{subj} {body}", re.I):
                    continue
                for mm in CODE_RX.finditer(body):
                    code = mm.group(1)
                    if code.lower() in ("is", "the", "below", "for", "will", "expires") or not re.search(r"\d", code):
                        continue
                    if verbose:
                        kind = "digits" if code.isdigit() else "alphanumeric"
                        print(f"  passcode email: {subj[:60]!r} from {frm[:45]!r} ({len(code)} {kind})", flush=True)
                    m.logout()
                    return code
            m.logout()
        except Exception as e:
            print("  imap:", type(e).__name__, str(e)[:80], flush=True)
        time.sleep(poll)
    return None


if __name__ == "__main__":
    c = find_passcode(time.time() - 900, timeout=15)
    print("found" if c else "none found")
