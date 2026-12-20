"""List Oracle emails received in the last N minutes (subject/sender only; no codes printed)."""
import email as em, imaplib, json, sys, time
from email.utils import parsedate_to_datetime
from pathlib import Path

mins = int(sys.argv[1]) if len(sys.argv) > 1 else 15
cfg = json.loads((Path(__file__).resolve().parents[2] / "email_config729.json").read_text(encoding="utf8"))
addr, pw = next(iter(cfg["profiles"].items()))
m = imaplib.IMAP4_SSL("imap.gmail.com"); m.login(addr, pw); m.select("INBOX")
_, data = m.search(None, "ALL")
since = time.time() - mins * 60
for i in data[0].split()[-25:][::-1]:
    _, raw = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
    msg = em.message_from_bytes(raw[0][1])
    try:
        ts = parsedate_to_datetime(msg["Date"]).timestamp()
    except Exception:
        continue
    if ts < since:
        break
    if "oracle" in (msg["From"] or "").lower():
        print(time.strftime("%H:%M", time.localtime(ts)), "|", (msg["From"] or "")[:45], "|", (msg["Subject"] or "")[:90])
m.logout()
