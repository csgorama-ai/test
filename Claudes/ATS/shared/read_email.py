"""Read-only: print the plain text + links of the newest email matching a Gmail search.
Usage: python3 read_email.py "gmail search"   e.g. "newer_than:2d from:zero-hash.breezy-mail.com" """
from __future__ import annotations

import email as em
import html
import imaplib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.otp import _creds  # noqa: E402


def main() -> int:
    query = sys.argv[1]
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(addr, pw)
    m.select('"[Gmail]/All Mail"', readonly=True)
    _, d = m.search(None, "X-GM-RAW", '"' + query.replace('"', '\\"') + '"')
    ids = d[0].split()
    print(f"{len(ids)} match(es)")
    if not ids:
        return 1
    _, raw = m.fetch(ids[-1], "(BODY.PEEK[])")
    msg = em.message_from_bytes(raw[0][1])
    print("SUBJECT:", msg["Subject"], "| FROM:", msg["From"], "| DATE:", msg["Date"])
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            h = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
            h = re.sub(r"(?is)<(style|head|script)[^>]*>.*?</\1>", " ", h)
            links = re.findall(r'href="([^"]+)"[^>]*>\s*([^<]{2,60})<', h)
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))
            print("TEXT:", t[:1500])
            print("LINKS:", [(x[1].strip(), x[0][:100]) for x in links][:10])
            break
    m.logout()
    return 0


if __name__ == "__main__":
    sys.exit(main())
