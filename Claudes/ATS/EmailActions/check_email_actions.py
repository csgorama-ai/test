"""Email action items - jainsandeep729@gmail.com (read-only; app password in ATS/email_config729.json).

Twice a day (launchd 08:00 and 20:30, /Volumes/Seagate/Launchers/scheduled_email_actions.sh):
  1. Looks at mail received in the last 2 days (the very first run: last 7 days).
  2. Drops threads you already replied to (a mail from you in the same Gmail thread after it arrived).
  3. Asks the AI (shared/llm_answer.llm_chat) which of the remaining mails need something from you.
  4. ntfy (topic in config/settings.json) AND an email to yourself with the action items + a Gmail link each;
     full report in EmailActions/logs/email_actions_<date>.txt.
Nothing is changed in the mailbox: the folder is opened read-only and bodies are read with BODY.PEEK.
Human speed (Claudes/AGENTS.md section 3): one Gmail login per run, 6-15 s between IMAP reads / AI calls.
Usage: python3 check_email_actions.py [--days N] [--dry-run]   (--dry-run: print only, no ntfy, state kept)
"""
from __future__ import annotations
import argparse
import email as em
import imaplib
import json
import random
import re
import sys
import time
from datetime import datetime
from email.header import decode_header, make_header
from email.utils import parseaddr
from pathlib import Path

ATS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS))
from shared.otp import _body, _creds  # noqa: E402
from shared import common as C  # noqa: E402
from shared.human import pause, signin_allowed, check_block, SiteBlocked  # noqa: E402
from shared.llm_answer import llm_chat  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
LOGS = HERE / "logs"
STATE = DATA / "state.json"          # {"first_run_done": "...", "last_run": "..."}
CACHE = DATA / "classified.json"     # Message-ID -> AI verdict, so a mail is classified only once
SITE = "imap.gmail.com"
FIRST_DAYS, DAYS = 7, 2
HEAD_BATCH, BODY_BATCH = 150, 20   # mails per IMAP read: headers are small, bodies are not
SCREEN_BATCH, AI_BATCH = 40, 12    # mails per AI call: subject screening, full check
NOISE = ('-in:sent -from:me -category:promotions -category:social -category:forums '
         '-"verification code" -"security code" -"one-time password" -OTP')
# used only when every AI provider fails, so action mails are still reported
FALLBACK_RE = re.compile(r"interview|assessment|action required|please (reply|respond|confirm|complete|submit|share)|"
                         r"deadline|due (date|on|by)|awaiting your|reminder|incomplete|schedule|offer letter|"
                         r"documents? (required|needed|pending)|kindly", re.I)
HUMAN_RULE = (
    "Only email WRITTEN PERSONALLY BY A HUMAN to Sandeep counts: a recruiter, hiring manager, HR person, "
    "college / TPO / faculty, partner or contact writing to him (also a person's message relayed as 'Name via "
    "LinkedIn'). Automated / system email NEVER counts, even when it asks him to act: job-portal and ATS "
    "notices (Workday, Breezy, ADP, 'Career Opportunities', 'Recruiting Update', 'complete your application', "
    "'additional information needed', 'verify your account'), job alerts, newsletters, marketing, receipts, "
    "delivery-failure bounces, account / security notices and his own automation reports. ")
SCREEN = (
    "You pre-screen the inbox of Sandeep Jain, a Program / Project Manager in India who is job hunting and "
    "runs the InternSafar and PlacementHub student / college initiatives. " + HUMAN_RULE +
    "From sender and subject only, mark every email that could be a personal message from a human that may "
    "need his reply or action. When unsure whether a human wrote it, mark it. "
    'Answer ONLY with JSON: {"maybe": [<numbers of the emails to look at>]}')
SYSTEM = (
    "You triage the inbox of Sandeep Jain, a Program / Project Manager in India who is actively job hunting "
    "and also runs the InternSafar and PlacementHub student / college initiatives. " + HUMAN_RULE +
    "For each email: action = true ONLY if a human wrote it personally AND it needs Sandeep to reply or do "
    "something (answer a question, pick an interview slot, send documents, confirm, follow up). "
    'Answer ONLY with JSON: {"items": [{"n": <number>, "action": true|false, "human": true|false, '
    '"what": "<what to do, max 15 words>", "priority": "high|medium|low", "due": "<date or empty>"}]} '
    "with one entry per email.")
SCREEN_MAX_FULL = 150   # up to this many mails (after the header filter) are all read in full, no pre-screen
VERDICT_VERSION = 2   # 2026-12-10: human-only rule (older cached verdicts are re-checked)
AUTO_FROM_RE = re.compile(r"no-?reply|do-?not-?reply|donotreply|notifications?@|notify@|mailer-daemon|postmaster|"
                          r"alerts?@|jobalerts?|news(letter)?@|marketing@|updates?@|info@|hello@|support@|"
                          r"@(myworkday|breezy-mail|smartrecruiters|greenhouse-mail|lever|ashbyhq|icims|"
                          r"workablemail|successfactors|taleo|ultipro|adp)\.", re.I)
LINKEDIN_PERSON_RE = re.compile(r"\bvia LinkedIn\b", re.I)


def automated(e: dict) -> str:
    """'' for mail that may be from a person, else why it is automated (headers / sender; no AI)."""
    addr = parseaddr(e.get("sender", ""))[1].lower()
    if LINKEDIN_PERSON_RE.search(e.get("sender", "")) and \
            re.search(r"messaged you|sent you a message|new message|replied|InMail", e.get("subject", ""), re.I):
        return ""                                   # a person's LinkedIn message relayed by email
    if (e.get("auto_submitted") or "no").lower() not in ("", "no"):
        return "Auto-Submitted header"
    if (e.get("precedence") or "").lower() in ("bulk", "list", "junk"):
        return "Precedence: " + e["precedence"]
    if e.get("list_unsubscribe"):
        return "List-Unsubscribe header (bulk mail)"
    if AUTO_FROM_RE.search(addr):
        return "automated sender " + addr
    return ""

def log(msg: str):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def hdr(v) -> str:
    try:
        return re.sub(r"\s+", " ", str(make_header(decode_header(v or "")))).strip()   # folded headers -> one line
    except Exception:
        return re.sub(r"\s+", " ", v or "").strip()


def load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p: Path, d):
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def gmail_search(m, query: str) -> list[bytes]:
    _, d = m.search(None, "X-GM-RAW", '"' + query.replace('"', '\\"') + '"')
    return d[0].split()


def fetch_meta(m, ids: list[bytes], with_headers: bool) -> dict:
    """seq id -> {thrid, received (epoch), headers?}. One IMAP read per HEAD_BATCH mails, paced."""
    what = "(X-GM-THRID INTERNALDATE" + (
        " BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID LIST-UNSUBSCRIBE PRECEDENCE AUTO-SUBMITTED)])"
        if with_headers else ")")
    out = {}
    for k in range(0, len(ids), HEAD_BATCH):
        if k:
            pause("between_pages")
        _, data = m.fetch(b",".join(ids[k:k + HEAD_BATCH]), what)
        for part in data:
            head = part[0] if isinstance(part, tuple) else part
            if not isinstance(head, bytes):
                continue
            mi = re.match(rb"(\d+) \(", head)
            th = re.search(rb"X-GM-THRID (\d+)", head)
            if not (mi and th):
                continue
            t = imaplib.Internaldate2tuple(head)
            rec = {"thrid": int(th.group(1)), "received": time.mktime(t) if t else 0}
            if with_headers and isinstance(part, tuple):
                h = em.message_from_bytes(part[1])
                rec.update(sender=hdr(h["From"]), subject=hdr(h["Subject"]) or "(no subject)",
                           msgid=(h["Message-ID"] or "").strip() or f"thr{rec['thrid']}-{rec['received']:.0f}",
                           list_unsubscribe=bool(h["List-Unsubscribe"]), precedence=(h["Precedence"] or "").strip(),
                           auto_submitted=(h["Auto-Submitted"] or "").strip())
            out[mi.group(1)] = rec
    return out


def fetch_bodies(m, ids: list[bytes]) -> dict:
    """seq id -> first ~800 chars of plain text (first 60 KB of each mail only, no attachments)."""
    out = {}
    for k in range(0, len(ids), BODY_BATCH):
        pause("between_pages")
        _, data = m.fetch(b",".join(ids[k:k + BODY_BATCH]), "(BODY.PEEK[]<0.60000>)")
        for part in data:
            if isinstance(part, tuple):
                mi = re.match(rb"(\d+) \(", part[0])
                if mi:
                    text = re.sub(r"\s+", " ", _body(em.message_from_bytes(part[1])))
                    out[mi.group(1)] = text[:800]
    return out


def ai(system: str, user: str, max_tokens: int) -> str:
    """llm_chat with 3 tries: the home router's DNS sometimes fails for a moment (see shared/dns_pin.py)."""
    for attempt in range(3):
        try:
            # background classification -> NVIDIA first, DeepSeek if it fails (llm_answer routing rule)
            return llm_chat(system, user, critical=False, max_tokens=max_tokens, json_mode=True)
        except Exception as e:
            if attempt == 2:
                raise
            wait = random.uniform(20, 40)
            log(f"  AI not reachable ({str(e).splitlines()[0][:60]}) - retry in {wait:.0f}s")
            time.sleep(wait)


def screen(batch: list[dict]) -> set[int]:
    """Stage 1: sender + subject only -> indexes (0-based) that may need action. On AI failure: keep all."""
    lines = [f"#{i + 1} FROM: {e['sender'][:70]} | SUBJECT: {e['subject'][:120]}" for i, e in enumerate(batch)]
    try:
        raw = ai(SCREEN, "\n".join(lines), 300)
        got = json.loads(re.search(r"\{.*\}", raw, re.S).group(0)).get("maybe", [])
        return {int(n) - 1 for n in got if 0 < int(n) <= len(batch)}
    except Exception as e:
        keep = {i for i, x in enumerate(batch) if FALLBACK_RE.search(x["subject"])}
        log(f"  AI screening failed ({str(e).splitlines()[0][:80]}) - subject keywords kept {len(keep)} of {len(batch)}")
        return keep


def classify(batch: list[dict]) -> list[dict]:
    lines = [f"#{i + 1} FROM: {e['sender'][:80]}\nSUBJECT: {e['subject'][:150]}\nTEXT: {e['text'][:600]}"
             for i, e in enumerate(batch)]
    try:
        raw = ai(SYSTEM, "\n\n".join(lines), 900)
        got = {int(x["n"]): x for x in json.loads(re.search(r"\{.*\}", raw, re.S).group(0)).get("items", [])}
        if len(got) < len(batch):
            raise ValueError(f"AI answered {len(got)} of {len(batch)}")
    except Exception as e:
        log(f"  AI classification failed ({str(e).splitlines()[0][:80]}) - keyword check for this batch")
        got = {}
    out = []
    for i, e in enumerate(batch, 1):
        v = got.get(i)
        if v is None:
            hit = FALLBACK_RE.search(e["subject"] + " " + e["text"])
            v = {"action": bool(hit), "what": f"check: mentions '{hit.group(0)}'" if hit else "",
                 "priority": "medium", "due": "", "by": "keywords"}
        human = v.get("human", True) is not False
        if LINKEDIN_PERSON_RE.search(e["sender"]) and re.search(r"messaged you|sent you a message", e["subject"], re.I):
            who = re.sub(r"\s*via LinkedIn.*$", "", parseaddr(e["sender"])[0] or "someone")
            human = True                    # a person's LinkedIn message (the reply is on LinkedIn, not by email)
            v = {**v, "action": True, "what": v.get("what") if v.get("human") else f"Reply to {who} on LinkedIn",
                 "priority": v.get("priority") or "medium"}
        out.append({"action": bool(v.get("action")) and human, "human": human, "what": str(v.get("what") or "")[:120],
                    "priority": str(v.get("priority") or "medium").lower(), "due": str(v.get("due") or "")[:40],
                    "by": v.get("by", "ai")})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=0, help="override the window (default 7 on the first run, then 2)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    state = load(STATE, {})
    days = a.days or (DAYS if state.get("first_run_done") else FIRST_DAYS)
    cache = load(CACHE, {})
    addr, pw = _creds()
    log(f"Email action items for {addr}: last {days} day(s)" + (" (first run)" if days == FIRST_DAYS and
                                                               not state.get("first_run_done") else ""))
    if not signin_allowed(SITE, log):
        C.notify("Email check skipped", "Gmail is paused (block or sign-in limit) - will try at the next run.",
                 tags="warning")
        return 2
    try:
        m = imaplib.IMAP4_SSL(SITE)
        m.login(addr, pw)
    except Exception as e:
        try:
            check_block(str(e), SITE, log)
        except SiteBlocked:
            pass
        log(f"Gmail login failed: {e}")
        C.notify("Email check FAILED", f"Gmail login failed: {str(e)[:200]}", tags="x")
        return 1
    try:
        m.select('"[Gmail]/All Mail"', readonly=True)
        ids = gmail_search(m, f"newer_than:{days}d {NOISE}")
        log(f"{len(ids)} mail(s) found - reading headers {HEAD_BATCH} at a time (human pace)")
        inbound = fetch_meta(m, ids, with_headers=True)
        pause("between_pages")
        sent = fetch_meta(m, gmail_search(m, f"newer_than:{days + 1}d in:sent"), with_headers=False)
        my_last = {}   # thread -> time of my newest mail in it
        for s in sent.values():
            my_last[s["thrid"]] = max(my_last.get(s["thrid"], 0), s["received"])
        replied = {k for k, e in inbound.items() if my_last.get(e["thrid"], 0) > e["received"]}
        auto = {k for k, e in inbound.items() if automated(e)}   # system mail: never reported (user 2026-12-10)
        pending = {k: e for k, e in inbound.items()
                   if k not in replied and k not in auto and parseaddr(e["sender"])[1].lower() != addr.lower()}
        log(f"{len(inbound)} mail(s) received, {len(sent)} sent by you, {len(replied)} already replied, "
            f"{len(auto)} automated (headers), {len(pending)} to check")
        fresh = lambda e: (cache.get(e["msgid"]) or {}).get("v") == VERDICT_VERSION
        new = [k for k, e in pending.items() if not fresh(e)]
        todo = []
        if len(new) <= SCREEN_MAX_FULL:   # short list: every mail is read in full (the subject-only screen
            todo, new = list(new), []      # dropped real replies from people, 2026-12-10)
        for n in range(0, len(new), SCREEN_BATCH):
            if n:
                pause("between_pages")
            keys = new[n:n + SCREEN_BATCH]
            log(f"  AI screening {n + 1}-{n + len(keys)} of {len(new)} (sender + subject)")
            keep = screen([pending[k] for k in keys])
            for i, k in enumerate(keys):
                if i in keep:
                    todo.append(k)
                else:   # bulk / FYI mail: no body read, no full check
                    cache[pending[k]["msgid"]] = {"action": False, "what": "", "priority": "low", "due": "",
                                                  "by": "screen", "v": VERDICT_VERSION,
                                                  "seen": datetime.now().strftime("%Y-%m-%d %H:%M")}
        log(f"  {len(todo)} mail(s) may need action - reading their text")
        if todo:
            bodies = fetch_bodies(m, [k.encode() if isinstance(k, str) else k for k in todo])
            for k in todo:
                pending[k]["text"] = bodies.get(k, "")
    finally:
        try:
            m.logout()
        except Exception:
            pass

    batch_keys = [k for k in pending if (cache.get(pending[k]["msgid"]) or {}).get("v") != VERDICT_VERSION]
    for n in range(0, len(batch_keys), AI_BATCH):
        if n:
            pause("between_pages")
        keys = batch_keys[n:n + AI_BATCH]
        log(f"  AI check {n + 1}-{n + len(keys)} of {len(batch_keys)}")
        for k, v in zip(keys, classify([pending[k] for k in keys])):
            cache[pending[k]["msgid"]] = {**v, "v": VERDICT_VERSION, "seen": datetime.now().strftime("%Y-%m-%d %H:%M")}

    items = []
    for k, e in pending.items():
        v = cache.get(e["msgid"], {})
        if v.get("action"):
            items.append({**e, **v, "new": not v.get("reported")})
    newest = {}
    for x in items:                       # one line per conversation: its newest mail
        if x["thrid"] not in newest or x["received"] > newest[x["thrid"]]["received"]:
            newest[x["thrid"]] = x
    items = list(newest.values())
    rank = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: (rank.get(x["priority"], 1), -x["received"]))

    lines = []
    for x in items:
        name = parseaddr(x["sender"])[0] or parseaddr(x["sender"])[1]
        when = datetime.fromtimestamp(x["received"]).strftime("%d %b %H:%M")
        lines.append(f"{'NEW ' if x['new'] else ''}[{x['priority'][:1].upper()}] {when} | {name[:40]} | "
                     f"{x['subject'][:90]}\n  -> {x['what']}{' (due ' + x['due'] + ')' if x['due'] else ''}\n"
                     f"  https://mail.google.com/mail/u/0/#all/{x['thrid']:x}")
    head = (f"{len(items)} email(s) from people not answered yet ({sum(x['new'] for x in items)} new). "
            f"Last {days} day(s): {len(inbound)} mails, {len(replied)} already replied by you; "
            f"automated / system mail is not listed.")
    report = head + "\n\n" + ("\n\n".join(lines) if lines else "Nothing needs you right now.")
    LOGS.mkdir(exist_ok=True)
    rp = LOGS / f"email_actions_{datetime.now():%Y%m%d_%H%M}.txt"
    rp.write_text(report + "\n", encoding="utf-8")
    print("\n" + report + f"\n\nReport: {rp}")
    if a.dry_run:
        save(CACHE, cache)   # verdicts are kept; nothing marked as reported, first-run window kept
        return 0

    title = f"Email: {len(items)} from people to answer" if items else "Email: nothing from people to answer"
    body = report if len(report) < 3800 else report[:3700] + f"\n... more in {rp.name}"
    C.notify(title, body, tags="email" if items else "white_check_mark", priority="high" if any(
        x["new"] and x["priority"] == "high" for x in items) else "default")
    # same report by email to yourself (full text; this mail is from you, so the next check skips it)
    pause("between_pages")
    C.email_self(f"[Email check {datetime.now():%d %b %H:%M}] {title}", report + f"\n\nReport file: {rp}")
    for x in items:
        cache[x["msgid"]]["reported"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    cutoff = time.time() - 14 * 86400   # keep 2 weeks of verdicts
    cache = {k: v for k, v in cache.items()
             if datetime.strptime(v.get("seen", "2000-01-01 00:00"), "%Y-%m-%d %H:%M").timestamp() > cutoff}
    save(CACHE, cache)
    state.setdefault("first_run_done", datetime.now().strftime("%Y-%m-%d %H:%M"))
    state["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    save(STATE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
