"""One ntfy gate for EVERY script on this Mac (user rule 2026-12-11, after a burst of ~30 LinkedIn failure messages:
ntfy.sh puts the topic on a long hold when too many arrive).
* At most ONE combined message in any 2-hour window (WINDOW; was 30 min until 2026-12-12), across all modules (ATS, Instagram, LinkedIn, Naukri, Twitter,
  WhatsApp, email check, failure report ...). The first message in a window is sent; every other one is NOT sent
  by ntfy.
* Telegram (@SandeepMacbot) gets the same combined message in the same 30-min window (user 2026-12-11:
  alerts only help when they are few). Email only when ntfy AND Telegram both fail.
* Messages that cannot be delivered (window used, or ntfy refused / HTTP 429 / network error) are queued in
  ntfy_queue.jsonl and later sent together as ONE email to the Gmail account (at most one email per EMAIL_GAP).
  The queue is flushed by the next blocked message or by flush() (launchd hourly: flush_ntfy_queue.command).
2026-12-13 (user): ntfy STOPPED completely (NTFY_OFF = True): the gate only sends to Telegram; email only when
Telegram fails. Callers are unchanged (their send_fn is simply never called).
2026-12-14 (user): "one-to-one mapping: every script, a separate Telegram message" (ONE_PER_MESSAGE = True): no 2-hour
window and no combining any more; every conclusion message goes out as its own Telegram, unchanged. The filters stay:
start / progress / warning / error messages and "nothing to report" messages are still not sent.
Use: from ntfy_gate import gate_send      gate_send(title, message, send_fn)   where send_fn() posts to ntfy and
     returns True/False. Never raises.
"""
from __future__ import annotations
import fcntl
import json
import smtplib
import time
from contextlib import contextmanager
from email.message import EmailMessage
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / "ntfy_gate_state.json"      # {"last_sent": epoch, "last_email": epoch}
QUEUE = HERE / "ntfy_queue.jsonl"
LOCK = HERE / "ntfy_gate.lock"
PAUSE = HERE / "ntfy_pause.json"           # {"until": epoch, "why": ...}: ntfy itself not used until then (Telegram still is)
WINDOW = 2 * 60 * 60                        # one combined message per 2 hours, all modules together (user 2026-12-12; was 30 min)
NTFY_OFF = True                             # user 2026-12-13: stop ntfy completely; every alert goes to Telegram only
ONE_PER_MESSAGE = True                      # user 2026-12-14: one Telegram per message, no window, no combining (WINDOW unused)
QUEUE_GAP = (6, 10)                         # seconds between Telegrams when several queued ones go out together
EMAIL_GAP = 60 * 60                         # one digest email per hour at most
EMAIL_CONFIG = Path("/Volumes/Seagate/Claudes/ATS/email_config729.json")


@contextmanager
def _locked():
    LOCK.touch(exist_ok=True)
    with open(LOCK, "r+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(d: dict):
    STATE.write_text(json.dumps(d), encoding="utf-8")


def _queue(title: str, message: str, why: str):
    with open(QUEUE, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "title": title, "message": message,
                            "why": why}, ensure_ascii=False) + "\n")


def _email(subject: str, body: str) -> bool:
    try:
        cfg = json.loads(EMAIL_CONFIG.read_text(encoding="utf-8"))
        addr, pw = next(iter(cfg["profiles"].items()))
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = addr, addr, subject
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(addr, pw)
            s.send_message(msg)
        return True
    except Exception as e:
        print(f"   (ntfy digest email failed: {type(e).__name__}: {e})")
        return False


def _flush_locked(force: bool = False) -> int:
    """Email every queued message as one digest (caller holds the lock). Returns how many were sent."""
    if not QUEUE.exists():
        return 0
    lines = [l for l in QUEUE.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not lines:
        return 0
    st = _state()
    if not force and time.time() - st.get("last_email", 0) < EMAIL_GAP:
        return 0
    items = []
    for l in lines:
        try:
            items.append(json.loads(l))
        except Exception:
            pass
    body = (f"{len(items)} notification(s) not sent by ntfy (one ntfy per 30 minutes across all scripts, "
            f"or ntfy refused them):\n\n" +
            "\n\n".join(f"[{x['at']}] {x['title']}  ({x['why']})\n{x['message']}" for x in items))
    if _email(f"[MacBook] {len(items)} notification(s) - digest {time.strftime('%d %b %H:%M')}", body):
        QUEUE.write_text("", encoding="utf-8")
        st["last_email"] = time.time()
        _save(st)
        return len(items)
    return 0


import re as _re
# user 2026-12-11: ntfy is only for the CONCLUSION of a job. Start / progress / warning / error messages are not
# sent at all (serious errors go into the once-a-day failure report, transient ones are dropped).
# 2026-12-16: a count such as "5 failed" is a run RESULT (status), not an error message -> allowed
_NOT_CONCLUSION = _re.compile(r"\b(start(ed|ing)?|progress|running|waiting|warning|retry|error|(?<!\d )failed|failure|"
                              r"crash(ed)?|stopped|blocked|skipped|needs? (a )?(manual )?sign.?in)\b|🚀|⏳|⚠|▶|❌|🛑|"
                              r"scrape: \+\d+ emails\s*$", _re.I)     # 2026-12-14: "+1000 emails" milestones = progress
_ALLOWED = _re.compile(r"^(Failures \(24 h\)|Daily failure report|(MAJOR|Minor) failures \(24 h\))", _re.I)   # daily failure messages (2026-12-15: major + minor)


# user 2026-12-12: no "nothing to report" messages (e.g. "WhatsApp: no new messages", "0 applied").
_NOTHING = _re.compile(r"\bno new (whatsapp )?messages?\b|nothing (new|to report)|^\W*0 (applied|comments?|new|jobs?|links?)\b|"
                       r"\b(finished|done|complete[d]?)\W+0 (applied|comments?|new|jobs?)\b|:\s*0 applied\b|"
                       r"^\W*\+0 \w+ (\(DB \d+\) )?\| \+0 \w+", _re.I)   # 2026-12-14: "+0 companies (DB n) | +0 emails"


def is_conclusion(title: str, message: str = "") -> bool:
    t = title or ""
    if _NOTHING.search(t) or _NOTHING.search((message or "")[:200]):
        return False
    return bool(_ALLOWED.search(t)) or not _NOT_CONCLUSION.search(t)


TG_TOKEN = Path.home() / "Downloads" / "Claudes" / "telegram_token.txt"
TG_CHAT = Path.home() / "Downloads" / "Claudes" / "telegram_chat_id.txt"



TG_SENT_IDS = Path.home() / "Downloads" / "Claudes" / "telegram_sent_ids.jsonl"   # 2026-12-26: for the daily cleanup


def _note_sent(raw: bytes) -> None:
    """Remember message_id + time of a message the bot sent (Telegram_Bot_Cleanup/clear_old_messages.py uses it).
    Never raises."""
    try:
        r = json.loads(raw)
        mid = (r.get("result") or {}).get("message_id")
        if mid:
            with open(TG_SENT_IDS, "a", encoding="utf-8") as f:
                f.write(json.dumps({"id": int(mid), "at": int(time.time())}) + "\n")
    except Exception:
        pass

def _telegram(title: str, body: str) -> bool:
    """Same combined message to Telegram (@SandeepMacbot, user 2026-12-11). Never raises."""
    try:
        import re as _r, urllib.request, urllib.parse
        tok = _r.search(r"\d{6,12}:[A-Za-z0-9_-]{30,}", TG_TOKEN.read_text(encoding="utf-8")).group(0)
        chat = TG_CHAT.read_text(encoding="utf-8").strip()
        text = f"{title}\n\n{body}"
        ok = True
        for i in range(0, len(text), 4000):                  # Telegram limit 4096 characters per message
            data = urllib.parse.urlencode({"chat_id": chat, "text": text[i:i + 4000],
                                           "disable_web_page_preview": "true"}).encode()
            with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20) as r:
                ok = ok and r.status == 200
                _note_sent(r.read())
        return ok
    except Exception as e:
        print(f"   (telegram send failed: {type(e).__name__})")
        return False


def telegram_document(path: str, caption: str = "", mime: str = "application/octet-stream") -> bool:
    """Send any file (CSV, PDF ...) to the same Telegram chat (user 2026-12-21, campus contacts CSV). Never raises."""
    try:
        import re as _r, urllib.request, uuid, os as _os
        tok = _r.search(r"\d{6,12}:[A-Za-z0-9_-]{30,}", TG_TOKEN.read_text(encoding="utf-8")).group(0)
        chat = TG_CHAT.read_text(encoding="utf-8").strip()
        b = uuid.uuid4().hex
        parts = [f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n".encode(),
                 f"--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption[:1000]}\r\n".encode(),
                 (f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{_os.path.basename(path)}\"\r\n"
                  f"Content-Type: {mime}\r\n\r\n").encode() + open(path, "rb").read() + b"\r\n",
                 f"--{b}--\r\n".encode()]
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendDocument", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            _ok = r.status == 200
            _note_sent(r.read())
            return _ok
    except Exception as e:
        print(f"   (telegram document failed: {type(e).__name__})")
        return False


def telegram_photo(path: str, caption: str = "") -> bool:
    """Send one image to the same Telegram chat (user 2026-12-21: X notice screenshots). Never raises."""
    try:
        import re as _r, urllib.request, uuid, os as _os
        tok = _r.search(r"\d{6,12}:[A-Za-z0-9_-]{30,}", TG_TOKEN.read_text(encoding="utf-8")).group(0)
        chat = TG_CHAT.read_text(encoding="utf-8").strip()
        b = uuid.uuid4().hex
        parts = [f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n".encode(),
                 f"--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption[:1000]}\r\n".encode(),
                 (f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{_os.path.basename(path)}\"\r\n"
                  "Content-Type: image/png\r\n\r\n").encode() + open(path, "rb").read() + b"\r\n",
                 f"--{b}--\r\n".encode()]
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendDocument", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            _ok = r.status == 200
            _note_sent(r.read())
            return _ok
    except Exception as e:
        print(f"   (telegram photo failed: {type(e).__name__})")
        return False
def ntfy_paused() -> float:
    """Hours left of a pause set with pause_ntfy() (0 = not paused). During a pause only Telegram is used
    (same 30-min window); email still only when Telegram fails too."""
    try:
        until = json.loads(PAUSE.read_text(encoding="utf-8")).get("until", 0)
    except Exception:
        return 0.0
    return max(0.0, (until - time.time()) / 3600)


def pause_ntfy(hours: float, why: str = ""):
    PAUSE.write_text(json.dumps({"until": time.time() + hours * 3600, "why": why,
                                 "set": time.strftime("%Y-%m-%d %H:%M"),
                                 "until_text": time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + hours * 3600))}),
                     encoding="utf-8")


def _pending() -> list[dict]:
    if not QUEUE.exists():
        return []
    out = []
    for l in QUEUE.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l))
        except Exception:
            pass
    return out


def _combined(items: list[dict]) -> tuple[str, str]:
    """One long ntfy for several messages (user 2026-12-11: combine them, do not send them one by one)."""
    if len(items) == 1:
        return items[0]["title"], items[0]["message"]
    title = f"{len(items)} updates: " + "; ".join(x["title"] for x in items)[:180]
    body = "\n\n".join(f"[{x['at'][11:16]}] {x['title']}\n{x['message']}" for x in items)
    return title, body



# 2026-12-18 user: a finished job-application run is ONE line "<source>: N submitted, M failed" - no company names,
# job titles or any other detail (those are in the 09:00 major / minor failure report). Applied to every
# job-application message here, whichever script sends it. LinkedIn per-wave messages are dropped (the cycle total
# follows). Skipped / crashed / error messages are not touched (they are failures).
import re as _re_job
_JOB_SRC = [("LinkedIn", r"linkedin|easy apply"), ("Naukri", r"naukri(?!gulf)"), ("Workday", r"workday"),
            ("ADP", r"\badp\b"), ("Breezy", r"breezy"), ("Guest ATS", r"guest ats"),
            ("Job portals", r"job portals|naukrigulf|hiredly|bayt")]
_JOB_SKIP = _re_job.compile(r"skipped|crash|error|stuck|started|pull|links|dry run|test run|limit", _re_job.I)


def job_short(title: str, message: str):
    """(title, '') for a finished job-application run, None to drop it, or the input unchanged."""
    t, m = title or "", message or ""
    src = next((n for n, rx in _JOB_SRC if _re_job.search(rx, t, _re_job.I)), None)
    if not src or _JOB_SKIP.search(t):
        return title, message
    if _re_job.search(r"\d+ submitted, \d+ failed", t):
        return t, ""
    if src == "LinkedIn" and not _re_job.search(r"total easy applies", m, _re_job.I):
        return None                                   # one wave of a cycle: the cycle total comes later
    both = f"{t}\n{m}"
    sub = (_re_job.search(r"total easy applies:\s*(\d+)", both, _re_job.I)
           or _re_job.search(r"applied:\s*(\d+)", both, _re_job.I)
           or _re_job.search(r"(\d+)\s+(?:applied|submitted)", both, _re_job.I))
    fail = _re_job.search(r"(\d+)\s+(?:failed|need a fix)|failed:?\s+(\d+)", both, _re_job.I)
    n_sub = sub.group(1) if sub else "0"
    n_fail = next((g for g in (fail.groups() if fail else ()) if g), "0")
    return f"{src}: {n_sub} submitted, {n_fail} failed", ""

def gate_send(title: str, message: str, send_fn) -> bool:
    """Conclusion messages only. Within 30 min of the last ntfy: queued. Otherwise the queue plus this message
    go out as ONE combined ntfy. If ntfy refuses / is unreachable, everything is emailed as one digest.
    send_fn(title, body) posts to ntfy (older callers: send_fn() posts this message as given)."""
    if not is_conclusion(title, message):
        return False
    short = job_short(title, message)                 # 2026-12-18: job runs = counts only
    if short is None:
        return False
    title, message = short
    try:
        with _locked():
            _queue(title, message, "waiting for the 30-min window")
            return _send_queue_locked(send_fn)
    except Exception as e:
        print(f"   (ntfy gate error, nothing sent: {type(e).__name__}: {e})")
        return False


def _send_each_locked(email_if_failed: bool = True) -> bool:
    """2026-12-14: every queued message as its own Telegram (oldest first). Sent ones leave the queue; ones Telegram
    refuses stay queued for the hourly retry, and are emailed as one digest so nothing is lost."""
    import random
    items = _pending()
    if not items:
        return False
    left, sent = [], 0
    for n, x in enumerate(items):
        if n and sent:
            time.sleep(random.uniform(*QUEUE_GAP))
        if _telegram(x["title"], x["message"]):
            sent += 1
        else:
            left.append(x)
    QUEUE.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in left), encoding="utf-8")
    if sent:
        st = _state()
        st["last_sent"] = time.time()
        _save(st)
    if left and email_if_failed:
        _flush_locked(force=True)      # Telegram refused: one email with what is still queued
    return sent > 0


def _send_queue_locked(send_fn, email_if_failed: bool = True) -> bool:
    if ONE_PER_MESSAGE:
        return _send_each_locked(email_if_failed)
    st = _state()
    if time.time() - st.get("last_sent", 0) < WINDOW:
        return False
    items = _pending()
    if not items:
        return False
    t, b = _combined(items)
    ok = False
    if not NTFY_OFF and not ntfy_paused():   # 2026-12-13: ntfy off for good (NTFY_OFF); 2026-12-12 pause still works
        try:
            try:
                ok = bool(send_fn(t, b))
            except TypeError:
                ok = bool(send_fn()) if len(items) == 1 else False
        except Exception:
            ok = False
    tg = _telegram(t, b)               # same combined message to Telegram, same 30-min window (user 2026-12-11)
    if ok or tg:
        QUEUE.write_text("", encoding="utf-8")
        st["last_sent"] = time.time()
        _save(st)
        return True
    if email_if_failed:
        _flush_locked(force=True)      # ntfy and Telegram both failed: one email with everything queued
    return False


def send_pending() -> bool:
    """Hourly: send whatever is queued as one ntfy once the window is free (flush_ntfy_queue.command)."""
    import urllib.request
    cfg = {}
    try:
        cfg = json.loads(Path("/Volumes/Seagate/Claudes/ATS/config/settings.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    url = f"{(cfg.get('ntfy_server') or 'https://ntfy.sh').rstrip('/')}/{cfg.get('ntfy_topic') or 'sandeep-macbook-claudes'}"

    def post(t, b):
        req = urllib.request.Request(url, data=b.encode("utf-8"), method="POST",
                                     headers={"Title": ("[MacBook] " + t).encode("ascii", "replace").decode()})
        with urllib.request.urlopen(req, timeout=20) as r:
            return 200 <= r.status < 300
    with _locked():
        return _send_queue_locked(post)


def flush(force: bool = False) -> int:
    with _locked():
        return _flush_locked(force)


if __name__ == "__main__":
    import sys
    if "--pause-hours" in sys.argv:
        pause_ntfy(float(sys.argv[sys.argv.index("--pause-hours") + 1]), "user request")
        print(PAUSE.read_text())
    elif "--resume" in sys.argv:
        PAUSE.unlink(missing_ok=True); print("ntfy resumed")
    elif "--email" in sys.argv:
        print("emailed:", flush(force=True))
    else:
        print("sent:", send_pending())
