"""Daily Telegram: job emails that need an EMAIL REPLY from Sandeep (not a portal / form / link).

User rule 2026-12-14: "If there is an email that requires an email reply, send it to me via Telegram ... focused only on
this particular agenda: that an email reply is required, not a portal reply." Schedule: daily (launchd, see README).

How it works
  1. Candidates come from the response handler's tracker (data/responses.db, table mail), which already sorted every mail:
       - interview / recruiter_question: always checked
       - questionnaire / incomplete / confirmation: checked only when the reply address is a person or a reply relay
         (e.g. Breezy candidate-...@x.breezy-mail.com), not an ATS system address (jobs@adp.com, no-reply@..., Workday);
         confirmations only when the subject is a "Re:" thread (plain "thank you for applying" mails are skipped)
     Each mail is checked once (table reply_check).
  2. One read-only IMAP login (All Mail). For each candidate: read the mail, skip it if Sandeep already replied in the
     thread, then DeepSeek / NVIDIA decides: does the sender expect an answer by REPLYING to this email?
  3. ONE Telegram message listing only the mails that need an email reply. Nothing is sent when there are none.
     If Telegram fails, the same items are retried on the next run.

Human speed (user rule 2026-12-09): one IMAP login per run, 6-10 s between mail reads. Never sends or changes mail.

Usage: python3 email_reply_needed.py [--days 3] [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime as dt
import email as em
import imaplib
import json
import random
import re
import sqlite3
import sys
import time
import urllib.parse
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATS = HERE.parent
sys.path.insert(0, str(ATS))
sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from shared.otp import _creds, _body  # noqa: E402
from shared.llm_answer import llm_chat  # noqa: E402

DB = HERE / "data" / "responses.db"
LOG_DIR = HERE / "logs"

ALWAYS = ("interview", "recruiter_question")
IF_PERSON = ("questionnaire", "incomplete", "confirmation")
NO_REPLY = re.compile(r"no-?reply|do-?not-?reply|donotreply|mailer-daemon|bounce", re.I)
SYSTEM_ADDR = re.compile(r"^jobs?(\+[^@]*)?@adp\.com$|myworkday\.com$|workday|notifications?@|^alerts?@|^updates?@|"
                         r"jobalerts\.|careeralerts\.|campaign\.|talent500\.co$|"
                         r"@[\w.-]*(icims|smartrecruiters|jobvite|taleo|successfactors|greenhouse-mail|lever)\.", re.I)
REPLY_SUBJECT = re.compile(r"^\s*(re|aw|sv)\s*:", re.I)

PROMPT = (
    "Sandeep Jain (Pune, India) applied to jobs. Decide whether this email needs him to answer by REPLYING TO THE EMAIL "
    "itself. Reply JSON only: {\"email_reply_needed\": true/false, \"reason\": \"one short sentence\", "
    "\"asks\": [\"each thing he must answer or send in the reply\"], \"deadline\": \"... or empty\", "
    "\"job_title\": \"... or empty\"}. TRUE when a person asks questions, asks for his CV / documents / availability / "
    "salary / notice period / interest, or asks him to propose interview times, and expects the answer by email. "
    "FALSE when the action is on a portal, form, questionnaire, assessment, scheduling link (Calendly etc.) or "
    "'log in to complete', when it is only a confirmation, rejection or status update, or when the email says not to reply.")


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + "[reply-needed] " + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG_DIR.mkdir(exist_ok=True)
    with open(LOG_DIR / f"responses_{time.strftime('%Y%m')}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists reply_check (msgid text primary key, checked_at text, needed integer,
                   reason text, asks text, reply_to text, alerted integer default 0, item text)""")
    return con


def addr_of(header_value: str) -> str:
    return (parseaddr(header_value or "")[1] or "").lower()


def is_person(addr: str) -> bool:
    return bool(addr) and not NO_REPLY.search(addr) and not SYSTEM_ADDR.search(addr)


def candidates(con, days: float) -> list[tuple]:
    since = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(timespec="seconds")
    rows = con.execute(
        "select m.msgid, m.received, m.sender, m.subject, m.kind, m.company, m.job_title, m.action from mail m "
        "left join reply_check r on r.msgid = m.msgid where r.msgid is null and m.handled_at >= ? "
        f"and m.kind in ({','.join('?' * (len(ALWAYS) + len(IF_PERSON)))}) order by m.handled_at",
        (since, *ALWAYS, *IF_PERSON)).fetchall()
    out = []
    for r in rows:
        if r[4] in IF_PERSON:
            if NO_REPLY.search(r[2]) or not is_person(addr_of(r[2])):
                continue                 # ATS system mail ("Do Not Reply", jobs@adp.com...): the action is on the portal
            if r[4] == "confirmation" and not REPLY_SUBJECT.search(r[3]):
                continue                 # plain "thank you for applying" auto-mail; a "Re:" thread may hide a question
        out.append(r)
    return out


def record(con, mid, needed, reason, asks="", reply_to="", item=""):
    con.execute("insert or replace into reply_check values (?,?,?,?,?,?,0,?)",
                (mid, dt.datetime.now().isoformat(timespec="seconds"), int(needed), reason[:500], asks[:1500],
                 reply_to[:200], item[:3000]))
    con.commit()


def gmail_link(mid: str) -> str:
    return "https://mail.google.com/mail/u/0/#search/" + urllib.parse.quote(f"rfc822msgid:{mid.strip('<>')}")


def fmt_item(company, sender, reply_to, subject, received, v, drafted, mid) -> str:
    try:
        when = parsedate_to_datetime(received).astimezone().strftime("%a %d %b %H:%M")
    except Exception:
        when = (received or "")[:22]
    asks = "\n".join(f"   - {q}" for q in (v.get("asks") or [])[:6]) or "   - see the email"
    title = v.get("job_title") or ""
    lines = [f"{company or parseaddr(sender)[0] or sender}{' - ' + title if title else ''}",
             f"   From: {sender}", f"   Reply goes to: {reply_to}", f"   Subject: {subject[:120]}",
             f"   Received: {when}", "   They ask:", asks]
    if v.get("deadline"):
        lines.append(f"   Deadline: {v['deadline']}")
    lines.append("   Reply draft: ready in Gmail Drafts (check and send)" if drafted else "   Reply draft: none, write it in Gmail")
    lines.append(f"   Open: {gmail_link(mid)}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=3, help="tracker mails handled in the last N days (default 3)")
    ap.add_argument("--dry-run", action="store_true", help="check and print only: no Telegram, no DB writes")
    a = ap.parse_args()
    con = db()
    todo = candidates(con, a.days)
    log(f"{len(todo)} candidate mail(s) to check")
    items = []
    if todo:
        addr, pw = _creds()
        me = addr.lower()
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=60)
        m.login(addr, pw)
        m.select('"[Gmail]/All Mail"', readonly=True)
        try:
            for n, (mid, received, sender, subject, kind, company, title, action) in enumerate(todo):
                if n:
                    time.sleep(random.uniform(6, 10))
                if not mid.startswith("<"):
                    log(f"  no Message-ID, cannot look up: {subject[:70]}")
                    a.dry_run or record(con, mid, 0, "no Message-ID")
                    continue
                _, d = m.uid("SEARCH", None, "X-GM-RAW", f'"rfc822msgid:{mid.strip("<>")}"')
                uids = d[0].split()
                if not uids:
                    log(f"  not found in Gmail: {subject[:70]}")
                    a.dry_run or record(con, mid, 0, "not found in Gmail")
                    continue
                _, raw = m.uid("FETCH", uids[0], "(X-GM-THRID BODY.PEEK[])")
                meta = raw[0][0].decode(errors="replace")
                msg = em.message_from_bytes(raw[0][1])
                reply_to = ", ".join(x[1] for x in getaddresses([msg.get("Reply-To") or msg.get("From") or ""]) if x[1])
                if not reply_to or all(NO_REPLY.search(x) for x in reply_to.split(", ")):
                    log(f"  no-reply address: {subject[:70]}")
                    a.dry_run or record(con, mid, 0, "no-reply address", reply_to=reply_to)
                    continue
                thr = re.search(r"X-GM-THRID (\d+)", meta)
                if thr:
                    _, s = m.uid("SEARCH", None, "X-GM-THRID", thr.group(1), "FROM", me)
                    if s[0].split():
                        log(f"  already replied: {subject[:70]}")
                        a.dry_run or record(con, mid, 0, "already replied", reply_to=reply_to)
                        continue
                body = re.sub(r"\s+", " ", _body(msg))
                hint = ("" if any(is_person(x) for x in reply_to.split(", ")) else
                        "NOTE: the reply address is an ATS system address; answer TRUE only if the email clearly asks "
                        "for a reply by email.\n")
                try:
                    raw_v = llm_chat(PROMPT, f"{hint}FROM: {sender}\nREPLY-TO: {reply_to}\nSUBJECT: {subject}\n\n{body[:4000]}",
                                     critical=False, max_tokens=400, json_mode=True)
                    v = json.loads(re.search(r"\{.*\}", raw_v, re.S).group(0))
                except Exception as e:
                    log(f"  check failed (next run retries): {str(e)[:80]}")
                    continue
                needed = bool(v.get("email_reply_needed"))
                log(f"  {'REPLY NEEDED' if needed else 'no email reply'}: {(company or '')[:30]} | {subject[:70]} "
                    f"- {str(v.get('reason', ''))[:100]}")
                item = fmt_item(company, sender, reply_to, subject, received, v, "draft saved" in (action or ""), mid) \
                    if needed else ""
                if not a.dry_run:
                    record(con, mid, needed, str(v.get("reason", "")), json.dumps(v.get("asks") or []), reply_to, item)
                if needed:
                    items.append(item)
        finally:
            try:
                m.logout()
            except Exception:
                pass
    if a.dry_run:
        print("\n\n".join(items) or "(nothing needs an email reply)")
        return 0
    # everything still not alerted (this run + earlier runs where Telegram failed)
    pend = con.execute("select msgid, item from reply_check where needed = 1 and alerted = 0 and item != ''").fetchall()
    if not pend:
        log("nothing needs an email reply")
        return 0
    body = ("These job emails need an answer by REPLYING TO THE EMAIL (not a portal or form). "
            "Open each one in Gmail and reply.\n\n" + "\n\n".join(f"{i}. {it}" for i, (_, it) in enumerate(pend, 1)))
    from ntfy_gate import _telegram
    if _telegram(f"Email reply needed ({len(pend)})", body):
        con.executemany("update reply_check set alerted = 1 where msgid = ?", [(p[0],) for p in pend])
        con.commit()
        log(f"Telegram sent: {len(pend)} item(s)")
    else:
        log("Telegram failed; the next run sends these again")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
