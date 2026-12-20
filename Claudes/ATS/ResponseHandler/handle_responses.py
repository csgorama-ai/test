"""Handle replies to Sandeep's job applications (user rule 2026-12-12/13: "handling the responses should be a project by
itself ... wherever it can be handled by the script, it should be handled by the script").

Every run (launchd every 2 hours) reads new mail in jainsandeep729@gmail.com (one IMAP login, read-only apart from the
reply drafts it saves), sorts each job-related email into one kind and acts on it:

  kind               what the script does                                                     Sandeep
  ----------------   ------------------------------------------------------------------------  ---------------------------
  verification       Breezy code / ADP security code: left to the scripts that use them       -
                     (BreezyHR/03_Verify_Applications runs after each Breezy apply)
  incomplete         ADP "Additional Information Needed" / "profile incomplete" / "complete    -
                     your application": queued in ADP's follow-up (runs 17:35)
  questionnaire      screening / assessment link no script completes                         Telegram + email (link, deadline)
  confirmation       "thank you for applying": application marked CONFIRMED in the tracker   -
  rejection          "other candidates": application marked REJECTED                         - (in the daily summary)
  interview          call / interview / availability request                                 IMMEDIATE Telegram + email +
                                                                                              DeepSeek reply saved as a Gmail draft
  recruiter_question recruiter asks CTC, notice period, location, CV, availability...         DeepSeek reply saved as a Gmail
                                                                                              draft + Telegram (send it from Gmail)
  other              newsletters, job alerts, unrelated                                       ignored

Replies are never sent by the script (draft-first, 2026-12-13): they are saved in Gmail Drafts as a reply in the same
thread, ready to send with one click. Answers come from ATS/config/answers.json + applicant.json + the CV.
Tracker: ResponseHandler/data/responses.db (tables mail, applications). Daily summary at the 20:00 run.

Usage: python3 handle_responses.py [--hours 26] [--dry-run] [--summary]
"""
from __future__ import annotations

import argparse
import datetime as dt
import email as em
import imaplib
import json
import re
import sqlite3
import sys
import time
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime, make_msgid, formatdate
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATS = HERE.parent
sys.path.insert(0, str(ATS))
sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from shared.otp import _creds, _body  # noqa: E402
from shared.llm_answer import llm_chat  # noqa: E402

DB = HERE / "data" / "responses.db"
LOG_DIR = HERE / "logs"
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]

# quick rules first (no AI call); DeepSeek only for mails these do not settle
RULE_KINDS = [
    # surveys / feedback requests about the hiring experience: not a questionnaire for the application
    ("other", re.compile(r"experience survey|feedback survey|candidate survey|rate your (candidate )?experience", re.I)),
    # job-portal nudges about Sandeep's own profile (Bayt "Employers want to see your education", "profile 40% complete")
    ("profile", re.compile(r"want to see your (education|experience|skills)|(complete|update|improve) your (cv|profile)|"
                           r"profile is \d+% complete|education details (are )?(not complete|missing)|add your education", re.I)),
    ("verification", re.compile(r"verify your application|verification code|security code|one[- ]time (pass)?code|passcode", re.I)),
    ("incomplete", re.compile(r"additional information needed|profile is incomplete|more information is required|"
                              r"complete your (application|profile)|finish your application|incomplete application", re.I)),
    ("questionnaire", re.compile(r"screening questionnaire|complete (a|the|your)? ?(brief )?(screening )?questionnaire|"
                                 r"online assessment|complete (the|your) assessment|coding (test|challenge)|take the test", re.I)),
    ("rejection", re.compile(r"(decided|chosen|decision) to (move forward|proceed|pursue) with other|not (be )?(moving|move) forward|"
                             r"unfortunately,? (we|you|your)|position has been filled|not been selected|unsuccessful|"
                             r"regret to inform|will not be progressing|no longer under consideration|"
                             r"(move forward|proceed|continue) with (a few |some |another |other |the )?(candidates?|applicants?)|"
                             r"(candidates|applicants) whose (experience|background|skills|qualifications) more closely|"
                             r"not (a|the right) (match|fit) for this (role|position)|decided not to (proceed|move forward|pursue)", re.I)),
    ("confirmation", re.compile(r"thank you for (applying|your application|your interest)|application (has been |was )?(received|submitted)|"
                                r"we.ve received your application|successfully (applied|submitted)|next steps for your application", re.I)),
]
JOB_HINT = re.compile(r"applic|position|role|job|candidate|interview|recruit|hiring|career|talent|vacanc|opening|resume|\bcv\b", re.I)
NOISE_FROM = re.compile(r"linkedin\.com|naukri\.com|indeed|glassdoor|jobalert|job-alert|newsletter|marketing|noreply@medium|"
                        r"substack|quora|youtube|google\.com|facebook|instagram|twitter|x\.com|elasticemail|brevo", re.I)
KIND_PROMPT = (
    "You sort emails received by a senior programme / delivery leader (Sandeep Jain, Pune, India) who has applied to many "
    "jobs. Reply JSON only: {\"kind\": one of [interview, recruiter_question, questionnaire, incomplete, confirmation, "
    "rejection, verification, other], \"company\": \"...\", \"job_title\": \"...\", \"deadline\": \"... or empty\", "
    "\"questions\": [\"each concrete question the sender asks Sandeep\"], \"link\": \"action link if any\"}. "
    "interview = asks to schedule / attend a call, interview or meeting, or asks for availability. recruiter_question = a "
    "person asks for information (CTC, notice period, location, updated CV, interest, visa...) to be answered by REPLYING "
    "to the email. questionnaire = he must open a link and fill a form, questionnaire, assessment or test. other = job "
    "alerts, newsletters, marketing, social updates, candidate-experience / feedback surveys, anything not about one of "
    "his applications. company = the hiring company, never the ATS (Workday, ADP, Breezy, Greenhouse...).")


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG_DIR.mkdir(exist_ok=True)
    with open(LOG_DIR / f"responses_{time.strftime('%Y%m')}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def hdr(v) -> str:
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def db() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists mail (msgid text primary key, received text, sender text, subject text,
                   kind text, company text, job_title text, action text, detail text, handled_at text)""")
    con.execute("""create table if not exists applications (company text, job_title text, status text, last_mail text,
                   updated text, primary key (company, job_title))""")
    return con


def strip_css(body: str) -> str:
    """HTML mails (Breezy / Workday / HubSpot) start with inline CSS that pushes the text past the 3,000 characters the
    rules read: drop '*|MC:SUBJECT|*', 'selector { ... }' blocks and @media wrappers."""
    t = body.replace("*|MC:SUBJECT|*", " ")
    for _ in range(3):
        t = re.sub(r"[^{}]{0,300}\{[^{}]*\}", " ", t)
    t = re.sub(r"\s*\}\s*", " ", t)
    return re.sub(r"\s+", " ", t).strip()
ATS_NAME = re.compile(r"no-?reply|workday|\badp\b|breezy|greenhouse|lever|icims|talent ?acquisition|recruit|careers?$|"
                      r"^hr$|^jobs$|smartrecruiters|jobvite|taleo|successfactors|notification", re.I)
def company_of(sender: str, subject: str, body: str) -> str:
    name, addr = parseaddr(sender)
    if "breezy-mail.com" in addr.lower():           # Breezy: sender is often the recruiter's own name; subject has the company
        m = re.search(r"^(?:(?:re|fw|fwd):\s*)*(?:your recent application to\s+)?([A-Z][\w&.,'\- ]{1,50}?)\s+(?i:opportunity|application)\b",
                      subject, re.I)
        if m and not re.match(r"(?i)(your|thank|regarding|head|senior|director|project)\b", m.group(1)):
            return m.group(1).strip(" .-")[:80]
        m = re.search(r"(?i)application (?:to|with|for)\s+([A-Z][\w&.\-]*(?:\s+[A-Z&][\w&.\-]*){0,4})", subject)
        if m:
            return m.group(1).strip(" .-")[:80]
    name = re.sub(r"\s*(career opportunities|recruiting update|talent acquisition|careers?|recruiting|recruitment( team)?|hr|"
                  r"jobs|hiring team|people (team|services)|team)\s*$", "", name, flags=re.I).strip(' "')
    if name and not ATS_NAME.search(name) and len(name.split()) <= 6:
        return name[:80]
    s = subject
    pats = [r"(?i:your) ([A-Z][\w&.\-]*(?: [A-Z&][\w&.\-]*){0,3}) (?i:application|job application)",  # "Your Sanofi Application"
            r"^([A-Z][\w&.\- ]{1,40}?)\s*\|",                                   # "ZEISS | Your application"
            r"^([A-Z][\w&.\- ]{1,40}?)\s+(?:(?i:careers|job application)|- R\d)",     # "GE Vernova Job Application Update"
            r"(?i:applying to|application to|interest in|application with|applied to|application at|position at|role at|"
            r"\bwith|\bat|\bin)\s+([A-Z][\w&.\-]*(?:\s+[A-Z&][\w&.\-]*){0,4})"]
    for p in pats:
        m = re.search(p, s)
        if m and not re.match(r"(?i)(your|the|our|a|an|this|project|program|senior|director|head|manager|update|thank|"
                              r"we|reminder|re|fw|next|application|job|position|role)\b", m.group(1)):
            return m.group(1).strip(" .-!:")[:80]
    local, dom = (addr.split("@") + [""])[:2] if "@" in addr else ("", "")
    if re.search(r"myworkday\.com|breezy-mail\.com", dom, re.I):     # tenant: priceline@myworkday.com, x@aimpoint-digital.breezy-mail.com
        ten = local if "myworkday" in dom.lower() else dom.split(".")[0]
        if not re.match(r"(?i)candidate|no-?reply|wd\d|$", ten):
            return ten.replace("-", " ").title()
    m = re.search(r"(?:at|with|from|join)\s+([A-Z][\w&.\- ]{2,40}?)(?:[.,!]|\s+(?:team|for|as))", body[:600])
    if m:
        return m.group(1).strip()
    if re.search(r"myworkday|adp\.com|breezy|greenhouse|lever\.co|icims|smartrecruiters|jobvite|taleo", dom, re.I):
        return ""                                             # an ATS domain is not the company: leave it blank
    return re.sub(r"^(mail|email|jobs|careers|hr|talent)\.", "", dom).split(".")[0].title()


def classify(subject: str, body: str, sender: str) -> dict:
    body = strip_css(body)
    text = f"{subject}\n{body[:3000]}"
    for kind, rx in RULE_KINDS:
        if kind == "profile" and not re.search(r"bayt\.com|naukrigulf|hiredly", sender, re.I):
            continue                                      # ADP / Workday "complete your profile" = an application, not a portal
        if rx.search(subject if kind == "other" else text):   # surveys: subject only (rejections often end with one)
            if kind == "confirmation" and re.search(r"interview|schedule|availability|call with|questions|complete the form|"
                                                    r"breezy\.hr/q/", text, re.I):
                break                                     # a thank-you that also asks for a call / form: let the AI decide
            if kind == "incomplete" and re.search(r"no-?reply@[\w.-]+\.breezy-mail\.com", sender, re.I):
                kind = "verification"                     # Breezy "Complete your application" = the verify-your-email mail
            elif kind == "incomplete" and re.search(r"talent500", sender, re.I):
                kind = "questionnaire"                    # Talent500 "Complete Application" = their screening form
            return {"kind": kind, "company": company_of(sender, subject, body), "job_title": "", "questions": [],
                    "link": "", "deadline": "", "by": "rule"}
    if NOISE_FROM.search(sender) or not JOB_HINT.search(text):
        return {"kind": "other", "company": "", "job_title": "", "questions": [], "link": "", "deadline": "", "by": "rule"}
    try:
        raw = llm_chat(KIND_PROMPT, f"FROM: {sender}\nSUBJECT: {subject}\n\n{body[:4000]}", critical=True,
                       max_tokens=600, json_mode=True)
        d = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        d["by"] = "deepseek"
        if not d.get("company") or ATS_NAME.search(d.get("company", "")):
            d["company"] = company_of(sender, subject, body)
        return d
    except Exception as e:
        log("  classify failed:", str(e)[:100])
        return {"kind": "other", "company": "", "job_title": "", "questions": [], "link": "", "deadline": "", "by": "error"}


def facts() -> str:
    keep = [r for r in RULES if r.get("type") in ("number", "text", "select") and (r.get("answer") or r.get("text"))]
    lines = [f"- {r['match'][:60]}: {r.get('text') or r.get('answer')}" for r in keep[:60]]
    return (f"Name: {A['first_name']} {A['last_name']}; email {A['email']}; phone +91 {A['phone']}; based in {A['city']}, India; "
            f"LinkedIn {A.get('linkedin_url', '')}. Latest role: {A['latest_job']['title']} at {A['latest_job']['company']}.\n"
            "Approved answers (question pattern: answer):\n" + "\n".join(lines))


def draft_reply(kind: str, subject: str, body: str, sender: str, info: dict) -> str:
    want = ("Reply warmly and confirm interest; offer three concrete time windows on the next 3 working days between 10:00 "
            "and 18:00 IST, or ask them to propose a time; mention he can do video calls."
            if kind == "interview" else
            "Answer every question asked, using ONLY the approved answers and facts below; where something is not covered, "
            "write [PLEASE FILL: <what>] instead of guessing. Offer to share the CV if not attached.")
    sysmsg = (f"You write short, professional email replies for Sandeep Jain to recruiters. {want} 60-150 words, plain "
              f"text, no subject line, no placeholders except [PLEASE FILL: ...], sign off as 'Sandeep Jain'.\n\nFACTS:\n{facts()}")
    try:
        return llm_chat(sysmsg, f"EMAIL FROM {sender}\nSUBJECT: {subject}\n\n{body[:4000]}", critical=True, max_tokens=500).strip()
    except Exception as e:
        log("  reply draft failed:", str(e)[:100])
        return ""


def save_gmail_draft(m: imaplib.IMAP4_SSL, msg, reply_text: str) -> bool:
    """Reply in the same thread, saved in [Gmail]/Drafts (never sent by the script)."""
    try:
        addr, _ = _creds()
        d = EmailMessage()
        d["From"] = f"{A['first_name']} {A['last_name']} <{addr}>"
        d["To"] = msg.get("Reply-To") or msg.get("From")
        subj = hdr(msg.get("Subject"))
        d["Subject"] = subj if subj.lower().startswith("re:") else f"Re: {subj}"
        if msg.get("Message-ID"):
            d["In-Reply-To"] = msg["Message-ID"]
            d["References"] = (msg.get("References", "") + " " + msg["Message-ID"]).strip()
        d["Date"] = formatdate(localtime=True)
        d["Message-ID"] = make_msgid(domain="gmail.com")
        d.set_content(reply_text)
        typ, _ = m.append('"[Gmail]/Drafts"', "\\Draft", imaplib.Time2Internaldate(time.time()), d.as_bytes())
        return typ == "OK"
    except Exception as e:
        log("  could not save draft:", str(e)[:100])
        return False


def tell(title: str, body: str, email_too: bool = True):
    try:
        from ntfy_gate import _telegram
        _telegram(title, body[:3800])
    except Exception as e:
        log("  telegram failed:", e)
    if email_too:
        try:
            import smtplib
            addr, pw = _creds()
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = addr, addr, f"[MacBook] {title}"
            msg.set_content(body)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
                s.login(addr, pw); s.send_message(msg)
        except Exception as e:
            log("  email to self failed:", e)


def set_status(con, company: str, title: str, status: str, mail: str):
    if not company:
        return
    rank = {"applied": 1, "confirmed": 2, "needs_info": 3, "questionnaire": 3, "not_eligible": 4, "rejected": 4, "interview": 5}
    cur = con.execute("select status from applications where company = ? and job_title = ?", (company, title or "")).fetchone()
    if cur and rank.get(cur[0], 0) > rank.get(status, 0) and not (status == "rejected"):
        return
    con.execute("insert or replace into applications values (?,?,?,?,?)",
                (company, title or "", status, mail, dt.datetime.now().isoformat(timespec="seconds")))


def summary(con) -> str:
    since = (dt.datetime.now() - dt.timedelta(hours=24)).isoformat(timespec="seconds")
    rows = con.execute("select kind, company, job_title, action from mail where handled_at >= ? and kind != 'other' "
                       "order by kind", (since,)).fetchall()
    if not rows:
        return ""
    by = {}
    for k, c, t, a in rows:
        by.setdefault(k, []).append(f"{c}{' - ' + t if t else ''}")
    order = ["interview", "recruiter_question", "questionnaire", "incomplete", "rejection", "confirmation", "verification"]
    names = {"interview": "Interview / call requests", "recruiter_question": "Recruiter questions (drafts in Gmail)",
             "questionnaire": "Questionnaires for you", "incomplete": "Incomplete (queued for ADP follow-up)",
             "rejection": "Rejections", "confirmation": "Applications confirmed", "verification": "Verification codes"}
    # 2026-12-18 user: details ONLY where Sandeep has to act (interviews, recruiter questions, questionnaires);
    # everything else is a count (rejections, confirmations, incomplete handled by ADP, verification codes).
    action = {"interview", "recruiter_question", "questionnaire"}
    out, counts = [], []
    for k in order:
        if k not in by:
            continue
        if k in action:
            out.append(f"ACTION - {names[k]} ({len(by[k])}):\n  " + "\n  ".join(sorted(set(by[k]))[:20]))
        else:
            counts.append(f"{names[k].split(' (')[0]}: {len(by[k])}")
    if counts:
        out.insert(0, ", ".join(counts) + ".")
    return "\n\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=26)
    ap.add_argument("--dry-run", action="store_true", help="classify and print only: no drafts, no alerts, no DB writes")
    ap.add_argument("--summary", action="store_true", help="also send the 24-hour summary")
    ap.add_argument("--quiet", action="store_true", help="mail older than 26 h is recorded in the tracker only (no drafts, "
                                                         "no alerts): first live run, so old mail does not flood Telegram")
    a = ap.parse_args()
    skipped = []    # requests for jobs he is not eligible for / not relevant: ONE "not worth your time" alert per run
    batch = []      # non-urgent items (questionnaires, non-ADP incomplete): ONE combined alert per run
    status_of = {"interview": "interview", "recruiter_question": "needs_info", "questionnaire": "questionnaire",
                 "incomplete": "needs_info", "confirmation": "confirmed", "rejection": "rejected"}
    con = db()
    addr, pw = _creds()
    def connect():
        c = imaplib.IMAP4_SSL("imap.gmail.com", timeout=60)
        c.login(addr, pw)
        c.select("INBOX", readonly=True)
        return c
    m = connect()
    def fetch(uid, part):
        """UID fetch; on a dropped connection wait 30 s and reconnect ONCE (UIDs stay valid across sessions)."""
        nonlocal m
        try:
            return m.uid("FETCH", uid, part)
        except (imaplib.IMAP4.abort, OSError) as e:
            log("  IMAP dropped:", str(e)[:80], "- reconnecting once in 30 s")
            time.sleep(30)
            m = connect()
            return m.uid("FETCH", uid, part)
    days = max(1, int(a.hours // 24) + 1)
    _, d = m.uid("SEARCH", None, "X-GM-RAW", f'"newer_than:{days}d -from:me -category:promotions -category:social"')
    ids = d[0].split()
    cut = dt.datetime.now().astimezone() - dt.timedelta(hours=a.hours)
    quiet_cut = dt.datetime.now().astimezone() - dt.timedelta(hours=26)   # --quiet: mail older than this = backlog
    log(f"{len(ids)} inbox mails in the last {days} day(s)")
    done = {r[0] for r in con.execute("select msgid from mail")}
    counts = {}
    for i in ids:
        try:
            _, h = fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID DATE FROM SUBJECT)])")
        except Exception as e:
            log("  IMAP lost again, stopping this run (next run carries on):", str(e)[:80])
            break
        hm = em.message_from_bytes(h[0][1])
        mid = hm.get("Message-ID") or f"{hm.get('Date')}|{hm.get('Subject')}"
        if mid in done:
            continue
        old_mail = False
        try:
            when = parsedate_to_datetime(hm["Date"])
            if when < cut:
                continue
            old_mail = when < quiet_cut
        except Exception:
            pass
        try:
            _, raw = fetch(i, "(BODY.PEEK[])")
        except Exception as e:
            log("  IMAP lost again, stopping this run (next run carries on):", str(e)[:80])
            break
        msg = em.message_from_bytes(raw[0][1])
        sender, subject = hdr(msg["From"]), re.sub(r"\s+", " ", hdr(msg["Subject"]))
        body = strip_css(re.sub(r"\s+", " ", _body(msg)))
        info = classify(subject, body, sender)
        kind = info.get("kind", "other")
        counts[kind] = counts.get(kind, 0) + 1
        company, title = (info.get("company") or "")[:80], (info.get("job_title") or "")[:100]
        action, detail = "", ""
        if kind != "other":
            log(f"  {kind:18s} {company[:30]:30s} | {subject[:80]}")
        if a.dry_run:
            continue
        if a.quiet and old_mail:
            action = "backlog: recorded, no alert"
            if kind in status_of:
                set_status(con, company, title, status_of[kind], subject)
        elif kind in ("interview", "recruiter_question"):
            reply = draft_reply(kind, subject, body, sender, info)
            m.select('"[Gmail]/Drafts"')
            saved = bool(reply) and save_gmail_draft(m, msg, reply)
            m.select("INBOX", readonly=True)
            qs = "\n".join(f"- {q}" for q in (info.get("questions") or [])[:6])
            tell(("INTERVIEW REQUEST: " if kind == "interview" else "Recruiter question: ") + (company or sender)[:60],
                 f"From: {sender}\nSubject: {subject}\n{('Questions:\n' + qs) if qs else ''}\n\n"
                 f"{'Reply draft saved in Gmail Drafts (same thread) - check, edit and send:' if saved else 'Draft reply:'}\n\n{reply}")
            action = "draft saved + alert" if saved else "alert (draft not saved)"
            detail = reply[:1500]
            set_status(con, company, title, "interview" if kind == "interview" else "needs_info", subject)
        elif kind == "questionnaire" or (kind == "incomplete" and not re.search(r"adp\.com", sender, re.I)):
            # 2026-12-13 user: first check the job is worth his time (location / visa / citizenship / relevance);
            # ADP mails are checked inside the ADP follow-up instead (it opens the ADP pages).
            from shared import eligibility as E
            v = E.check_mail(sender, subject, body, company, log)
            verdict = v.get("verdict", "unclear")
            link = info.get("link") or (re.search(r"https?://\S+", body) or [""])[0]
            if verdict == "not_eligible":
                skipped.append(E.line(v) if v.get("title") else f"{(company or sender)[:40]} - {subject[:70]}: {v.get('reason', '')[:140]}")
                action = "not eligible: no action"; detail = json.dumps(v)[:1500]
                set_status(con, company, title or v.get("title", ""), "not_eligible", subject)
            else:
                what = "QUESTIONNAIRE" if kind == "questionnaire" else "INCOMPLETE"
                batch.append(f"{what} {(company or sender)[:50]} - {subject[:90]}\n  check: {verdict} - "
                             f"{v.get('reason', '')[:160]}\n  deadline: {info.get('deadline') or 'see email'}\n  {link[:200]}")
                action = f"batched alert ({verdict})"; detail = json.dumps(v)[:1500]
                set_status(con, company, title or v.get("title", ""),
                           "questionnaire" if kind == "questionnaire" else "needs_info", subject)
        elif kind == "incomplete":
            action = "left for ADP follow-up (17:35, eligibility checked there)"
            set_status(con, company, title, "needs_info", subject)
        elif kind == "profile":
            # 2026-12-13: portal profile gaps are fixed once per portal by the agent / portal scripts (e.g. JobPortals/
            # bayt_profile.py --cv-education); listed in the combined alert so a new gap is noticed
            dom = (re.search(r"@([\w.-]+)", sender) or [None, sender])[1].lower()
            week = (dt.datetime.now() - dt.timedelta(days=7)).isoformat(timespec="seconds")
            if con.execute("select 1 from mail where kind = 'profile' and sender like ? and handled_at >= ? "
                           "and action like 'batched%'", (f"%{dom}%", week)).fetchone():
                action = "profile (already reported this week)"
            else:
                batch.append(f"PROFILE {(company or sender)[:50]} - {subject[:90]} (portal profile gap; see TASKS.md)")
                action = "batched alert (profile)"
        elif kind == "confirmation":
            action = "tracker: confirmed"; set_status(con, company, title, "confirmed", subject)
        elif kind == "rejection":
            action = "tracker: rejected"; set_status(con, company, title, "rejected", subject)
        elif kind == "verification":
            action = "left for the Breezy / ADP scripts"
        con.execute("insert or replace into mail values (?,?,?,?,?,?,?,?,?,?)",
                    (mid, str(msg["Date"]), sender[:200], subject[:300], kind, company, title, action, detail,
                     dt.datetime.now().isoformat(timespec="seconds")))
        con.commit()
    try:
        m.logout()
    except Exception:
        pass
    log("handled:", counts or "nothing new")
    if batch and not a.dry_run:
        tell(f"Job emails needing you ({len(batch)})",
             "Job checked and worth doing (or unclear); no script completes these: open each email in Gmail and "
             "finish it.\n\n" + "\n\n".join(batch), email_too=False)
    if skipped and not a.dry_run:
        tell(f"Not worth your time: {len(skipped)}", "Nothing to do.", email_too=False)   # 2026-12-18: count only
    if a.summary and not a.dry_run:
        s = summary(con)
        if s:
            tell("Job responses: last 24 hours", s, email_too=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
