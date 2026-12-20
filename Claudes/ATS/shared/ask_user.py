"""Questions for Sandeep (user rule 2026-12-12): whenever a job application stops on a question the scripts
cannot answer, or an email asks him to complete a questionnaire, he is told on Telegram and by email
(jainsandeep729 -> itself), with a DeepSeek draft answer for each question, marked:
    FOR YOU     - only Sandeep can answer (salary, notice, availability, references, personal facts ...):
                  check / correct the draft
    FOR SCRIPT  - the script can fill it from the CV / approved answers once the draft is approved
Corrected answers go into config/answers.json, so the scripts answer them next time.

Sources (each item is sent once; data/ask_user_sent.json):
  --scan-results   needs_review applications of the last N hours in every ATS project (fields in "missing")
  --scan-email     emails asking for a questionnaire / screening / assessment that no script completes
Usage: python3 shared/ask_user.py [--scan-results] [--scan-email] [--hours 24] [--dry-run]
Human pace: one Gmail login per scan; one Telegram + one email per scan (not per question).
"""
from __future__ import annotations

import argparse
import datetime as dt
import email as em
import html
import imaplib
import json
import re
import smtplib
import sys
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path

ATS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS))
sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from shared.otp import _creds, _body  # noqa: E402

SENT = ATS / "data" / "ask_user_sent.json"
PROJECTS = ["ADP", "Phenom", "Teamtailor", "Manatal", "ZohoRecruit", "BreezyHR"]
# questions only Sandeep can answer (everything else: the script can fill it from the CV / answers)
FOR_YOU = re.compile(r"salary|ctc|compensation|pay\b|rate|notice|start date|available|availability|shift|days of the week|"
                     r"hours|relocat|travel|commute|reference|name of|their names|employer phone|supervisor|manager.s name|"
                     r"why (do )?you|cover letter|motivation|tell us|describe|explain|preferred|willing|"
                     r"relative|related to|family|criminal|convict|disab|veteran|gender|race|ethnic|"
                     r"current employee|worked (for|at)|previously (employed|worked)|non-?compete|visa|citizen", re.I)
# emails that ask for a questionnaire / assessment no script completes
ASK_RE = re.compile(r"screening questionnaire|complete (a|the|your)? ?(brief )?(screening )?questionnaire|"
                    r"complete (the|your) assessment|online assessment|application questions|answer (a few|the) questions|"
                    r"link expires", re.I)
HANDLED = re.compile(r"breezy-mail\.com|@adp\.com|myworkday|naukri|linkedin\.com", re.I)   # done by the scripts


def _load_sent() -> dict:
    try:
        return json.loads(SENT.read_text(encoding="utf-8"))
    except Exception:
        return {}


PROFILE_FIELDS = [   # form fields the scripts should have filled from config/applicant.json (a script fix, not a question)
    (r"address.*(line )?1|street|mailing address", lambda A: A.get("address_line1", "")),
    (r"address.*(line )?2", lambda A: A.get("address_line2", "")),
    (r"phone type|device type", lambda A: "Mobile"),
    (r"^\s*country\b", lambda A: A.get("country", "India")),
    (r"^\s*(state|province|region)\b", lambda A: "Maharashtra"),
    (r"^\s*(city|town)\b", lambda A: A.get("city", "")),
    (r"zip|postal|pin ?code", lambda A: A.get("postal_code", "")),
]


def _draft(question: str, job: str) -> tuple[str, str]:
    """(draft, kind): kind 'profile' = value from applicant.json (script fix needed), 'ai' = DeepSeek draft."""
    A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
    for rx, val in PROFILE_FIELDS:
        if re.search(rx, question, re.I):
            return val(A), "profile"
    try:   # straight to DeepSeek (the answer cache may hold 'no answer' for it): a draft for Sandeep to check
        from shared.llm_answer import llm_chat, _profile, _json_answer, SYSTEM
        ans = _json_answer(llm_chat(SYSTEM + "\n\n" + _profile(), f"JOB: {job}\nQUESTION: {question}\nTYPE: text\n",
                                    critical=True, json_mode=True))
        ans = ans.strip() if isinstance(ans, str) else ""
        if not ans:   # profile has no answer: still propose one for Sandeep to correct
            ans = llm_chat("You draft answers to job-application questions for the candidate to REVIEW before use. "
                           "Use his profile; where it gives no answer, propose the most sensible, honest default for a "
                           "senior programme / delivery leader based in Pune, India. Reply with the answer only, max 40 words.\n\n"
                           + _profile(), f"JOB: {job}\nQUESTION: {question}", critical=True, max_tokens=120).strip()
        return ans, "ai"
    except Exception:
        return "", "ai"


def from_results(hours: float) -> list[dict]:
    cut = dt.datetime.now() - dt.timedelta(hours=hours)
    items = []
    for proj in PROJECTS:
        f = ATS / proj / "data" / "apply_results.jsonl"
        if not f.exists():
            continue
        for l in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") != "needs_review" or not r.get("live", True):
                continue
            try:
                if dt.datetime.fromisoformat(r.get("finished", "")[:19]) < cut:
                    continue
            except Exception:
                continue
            qs = [q for q in (r.get("missing") or []) if isinstance(q, str)]
            qs = [re.sub(r"^error:\s*", "", q).strip() for q in qs]
            qs = [q for q in qs if len(q) > 6 and not re.search(r"please enter all required|^errors?$|is a required property", q, re.I)]
            if not qs:
                continue
            title = r.get("title") or ""
            from shared.guest_answers import title_ok
            if title and not re.search(r"united states|, [A-Z][a-z]+, ", title) and not title_ok(title):
                continue                                  # job no longer relevant (title filter)
            company = r.get("company") or re.sub(r"https?://([^/]+).*", r"\1", r.get("job", ""))
            items.append({"key": f"{proj}|{r.get('job')}", "where": f"{proj}: {title} @ {company}",
                          "link": r.get("job", ""), "questions": list(dict.fromkeys(qs))[:8],
                          "job": f"{title} | {company}"})
    return items


def from_email(hours: float) -> list[dict]:
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(addr, pw)
    m.select('"[Gmail]/All Mail"', readonly=True)
    days = max(1, int(hours // 24) + 1)
    q = (f'newer_than:{days}d -from:me ("questionnaire" OR "screening questions" OR "complete your assessment" OR '
         f'"application questions" OR "link expires")')
    _, d = m.search(None, "X-GM-RAW", '"' + q.replace('"', '\\"') + '"')
    items = []
    for i in d[0].split()[::-1][:30]:
        _, raw = m.fetch(i, "(BODY.PEEK[])")
        msg = em.message_from_bytes(raw[0][1])
        frm = msg["From"] or ""
        if HANDLED.search(frm):
            continue
        text = re.sub(r"\s+", " ", re.sub(r"@media[^{]*\{([^{}]*\{[^}]*\})*[^}]*\}|[.#a-z][\w .,:#>-]*\{[^}]*\}", " ", _body(msg)))
        if not ASK_RE.search(text):
            continue
        subj = re.sub(r"\s+", " ", msg["Subject"] or "")
        try:
            when = parsedate_to_datetime(msg["Date"]).astimezone().strftime("%d %b %H:%M")
        except Exception:
            when = ""
        k = ASK_RE.search(text)
        start = max(text.rfind("}", 0, k.start()) + 1, k.start() - 200)
        snippet = re.sub(r"^(\s*\.[\w-]+(\s+[a-z]+)?\s*,)+\s*", "", text[start:k.end() + 200]).strip()
        items.append({"key": f"email|{msg['Message-ID'] or subj}", "where": f"Email {when}: {subj[:110]}",
                      "link": "", "questions": [], "job": subj,
                      "note": f"From {frm[:60]}. {snippet}..."})
    m.logout()
    return items


def render(items: list[dict]) -> str:
    out = []
    for n, it in enumerate(items, 1):
        out.append(f"{n}. {it['where']}")
        if it.get("link"):
            out.append(f"   {it['link']}")
        if it.get("note"):
            out.append(f"   {it['note']}")
            out.append("   FOR YOU: open the email and complete it (no script handles this site).")
        for q in it["questions"]:
            d, kind = _draft(q, it["job"])
            if kind == "profile":
                out.append(f"   [FOR SCRIPT] {q[:120]}  -> from your profile: {d or '(missing in profile)'}  (script fix, nothing for you)")
                continue
            who = "FOR YOU" if FOR_YOU.search(q) else "FOR SCRIPT"
            out.append(f"   [{who}] {q[:160]}")
            out.append(f"      DeepSeek draft: {d[:300] if d else '(no draft - please answer)'}")
        out.append("")
    return "\n".join(out).strip()


def send(title: str, body: str) -> tuple[bool, bool]:
    from ntfy_gate import _telegram          # direct: questions for Sandeep are not held by the 2-hour gate
    tg = _telegram(title, body[:3800] + ("\n\n(full list in the email)" if len(body) > 3800 else ""))
    ok_mail = False
    try:
        addr, pw = _creds()
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = addr, addr, f"[MacBook] {title}"
        msg.set_content(body + "\n\nReply to the agent (Kiro) with corrected answers; they go into "
                               "ATS/config/answers.json so the scripts use them next time.")
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(addr, pw)
            s.send_message(msg)
        ok_mail = True
    except Exception as e:
        print("email failed:", type(e).__name__, e)
    return tg, ok_mail


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-results", action="store_true")
    ap.add_argument("--scan-email", action="store_true")
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--dry-run", action="store_true", help="print, do not send or record")
    a = ap.parse_args()
    sent = _load_sent()
    items = []
    if a.scan_results:
        items += from_results(a.hours)
    if a.scan_email:
        items += from_email(a.hours)
    items = [it for it in items if it["key"] not in sent]
    if not items:
        print("nothing new for Sandeep")
        return 0
    body = render(items)
    title = f"{len(items)} item(s) need your answers"
    print(title + "\n\n" + body)
    if a.dry_run:
        return 0
    tg, mail = send(title, body)
    print(f"telegram: {tg}  email: {mail}")
    if tg or mail:
        now = dt.datetime.now().isoformat(timespec="seconds")
        for it in items:
            sent[it["key"]] = now
        SENT.parent.mkdir(exist_ok=True)
        SENT.write_text(json.dumps(sent, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
