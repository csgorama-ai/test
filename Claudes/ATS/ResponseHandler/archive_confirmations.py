"""Daily: label and archive job-application mails that need nothing from Sandeep (jainsandeep729@gmail.com).

User 2026-12-16: "Too many confirmations of applications are making it difficult for me to go through my inbox":
  - "we received your application" mails, and (added later) mails where the employer says they are no longer
    considering him for the position -> Gmail label `ApplicationReceived` + archived (out of the Inbox; nothing is
    deleted: the mail stays in All Mail and under the label).
  - NOT by keywords ("every response is going to be different"): each mail's text is read by AI, which answers
    received / rejected / other and whether the mail asks him to do anything. Only received / rejected with no action
    are archived; everything else stays in the Inbox.
  - AI order per mail (user): an NVIDIA key picked at RANDOM; on failure another random key; then a third; the 4th try
    is DeepSeek. 6-10 s between tries. If NVIDIA failed on every key for 3 mails in a row, the rest of the run goes
    straight to DeepSeek (all keys failed 15-17 Dec; saves ~30 s of failing calls per mail) - logged.

Candidates: mails the response handler (handle_responses.py) classed as kind 'confirmation' or 'rejection'. Never:
  - mails the daily "email reply needed" check marked as needing a reply (reply_check needed = 1)
  - a person's "Re:" thread the reply check has not looked at yet (it waits for that check)
  - mails no longer in the Inbox (left as they are)
Each mail is decided once (table archived_confirmations, with the AI verdict).
Human speed (user rule 2026-12-09): one IMAP login per run; batches of 20 mails, 6-10 s between Gmail requests.
Telegram: one status line ("N archived: X received, Y rejections"), nothing when nothing was archived.
Usage: python3 archive_confirmations.py [--days 3] [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime as dt
import email as em
import glob
import imaplib
import json
import os
import random
import re
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATS = HERE.parent
sys.path.insert(0, str(ATS))
sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from shared.otp import _creds, _body  # noqa: E402
from shared.llm_answer import _deepseek  # noqa: E402

DB = HERE / "data" / "responses.db"
LOG_DIR = HERE / "logs"
LABEL = "ApplicationReceived"
BATCH = 20
REPLY_SUBJECT = re.compile(r"^\s*(re|aw|sv)\s*:", re.I)
NVIDIA_KEYS_DIR = "/Volumes/Seagate/Claudes/shared/nvidia_keys"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "google/gemma-3-12b-it"     # live model (llama-3.2-11b-vision is end-of-life)
NVIDIA_TRIES = 3
NVIDIA_GIVE_UP_AFTER = 3                   # mails in a row where every NVIDIA key failed
PROMPT = (
    "You read one email received by a job applicant (Sandeep Jain). Reply with JSON only: "
    '{"kind": "received" | "rejected" | "other", "action_needed": true | false, "reason": "a few words"}. '
    "received = it ONLY confirms that his application was received / submitted / is under review. "
    "rejected = the employer says they will not proceed with him / he is not selected / the position is filled / "
    "they chose other candidates. other = anything else: interview or call requests, questions, forms, assessments, "
    "requests for documents or information, offers, job alerts, newsletters, daily / weekly digests, inbox or task "
    "summaries, reminders, account or verification mails. "
    "action_needed = true if the email asks him to do ANYTHING (reply, click to complete, schedule, fill, upload, "
    "verify). A confirmation that also asks him to complete a step is kind other with action_needed true.")


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + "[archive] " + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG_DIR.mkdir(exist_ok=True)
    with open(LOG_DIR / f"responses_{time.strftime('%Y%m')}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists archived_confirmations (msgid text primary key, done_at text,
                   result text)""")
    cols = [r[1] for r in con.execute("pragma table_info(archived_confirmations)")]
    for c in ("verdict", "by_ai"):
        if c not in cols:
            con.execute(f"alter table archived_confirmations add column {c} text")
    con.execute("""create table if not exists reply_check (msgid text primary key, checked_at text, needed integer,
                   reason text, asks text, reply_to text, alerted integer default 0, item text)""")
    return con


def candidates(con, days: float) -> list[tuple[str, str]]:
    since = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(timespec="seconds")
    rows = con.execute("""
        select m.msgid, m.subject, r.needed from mail m
        left join archived_confirmations a on a.msgid = m.msgid
        left join reply_check r on r.msgid = m.msgid
        where m.kind in ('confirmation', 'rejection') and a.msgid is null and m.handled_at >= ? and m.msgid like '<%'
        order by m.handled_at""", (since,)).fetchall()
    out = []
    for mid, subject, needed in rows:
        if needed == 1:
            continue                                  # needs Sandeep's reply: stays in the Inbox
        if REPLY_SUBJECT.search(subject or "") and needed is None:
            continue                                  # a person's "Re:" thread not checked yet
        out.append((mid, subject or ""))
    return out


# ── AI check ────────────────────────────────────────────────────────────────
class AI:
    def __init__(self):
        self.keys = []
        for path in glob.glob(os.path.join(NVIDIA_KEYS_DIR, "*.json")):
            name = os.path.basename(path)
            if name.startswith(("_", ".")) or "heyroute" in name.lower() or name == "expired_keys.json":
                continue
            try:
                k = json.load(open(path, encoding="utf-8-sig")).get("api_key", "").strip()
                if k.startswith("nvapi-"):
                    self.keys.append((name, k))
            except Exception:
                continue
        self.nvidia_dead_in_row = 0
        self.nvidia_off = False
        self.used = {"nvidia": 0, "deepseek": 0, "none": 0}

    @staticmethod
    def _parse(raw: str) -> dict:
        d = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        kind = str(d.get("kind", "")).lower()
        if kind not in ("received", "rejected", "other"):
            raise ValueError(f"bad kind {kind!r}")
        return {"kind": kind, "action_needed": bool(d.get("action_needed")), "reason": str(d.get("reason", ""))[:120]}

    def classify(self, sender: str, subject: str, body: str) -> tuple[dict | None, str]:
        text = f"FROM: {sender}\nSUBJECT: {subject}\n\n{body[:3500]}"
        tried = 0
        if not self.nvidia_off and self.keys:
            from openai import OpenAI
            for n, (name, key) in enumerate(random.sample(self.keys, min(NVIDIA_TRIES, len(self.keys))), 1):
                if n > 1:
                    time.sleep(random.uniform(6, 10))
                tried += 1
                try:
                    c = OpenAI(api_key=key, base_url=NVIDIA_BASE, timeout=45, max_retries=0)
                    r = c.chat.completions.create(model=NVIDIA_MODEL, temperature=0, max_tokens=120,
                                                  messages=[{"role": "user", "content": f"{PROMPT}\n\n{text}"}])
                    v = self._parse(r.choices[0].message.content or "")
                    self.nvidia_dead_in_row = 0
                    self.used["nvidia"] += 1
                    return v, f"nvidia {name}"
                except Exception as e:
                    log(f"    NVIDIA {name} failed: {str(e)[:90]}")
            self.nvidia_dead_in_row += 1
            if self.nvidia_dead_in_row >= NVIDIA_GIVE_UP_AFTER:
                self.nvidia_off = True
                log(f"  NVIDIA failed on every key for {NVIDIA_GIVE_UP_AFTER} mails in a row - DeepSeek only for the rest of this run")
        if tried:
            time.sleep(random.uniform(6, 10))
        try:
            v = self._parse(_deepseek(PROMPT, text, 120, True))
            self.used["deepseek"] += 1
            return v, "deepseek"
        except Exception as e:
            log(f"    DeepSeek failed: {str(e)[:90]}")
            self.used["none"] += 1
            return None, "none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=3, help="mails handled in the last N days (default 3)")
    ap.add_argument("--dry-run", action="store_true", help="read + AI check only: no label, no archive, no DB rows")
    a = ap.parse_args()
    con = db()
    todo = candidates(con, a.days)
    log(f"{len(todo)} candidate mail(s)" + (" (dry run)" if a.dry_run else ""))
    if not todo:
        return 0
    ai = AI()
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=60)
    m.login(addr, pw)
    if not a.dry_run:
        m.create(LABEL)                               # "already exists" is fine
    m.select('"[Gmail]/All Mail"', readonly=a.dry_run)
    n_recv = n_rej = kept = not_in_inbox = not_found = 0
    now = dt.datetime.now().isoformat(timespec="seconds")
    try:
        for n in range(0, len(todo), BATCH):
            if n:
                time.sleep(random.uniform(6, 10))
            chunk = todo[n:n + BATCH]
            query = " OR ".join(f"rfc822msgid:{mid.strip('<>')}" for mid, _ in chunk)
            _, d = m.uid("SEARCH", None, "X-GM-RAW", f'"{query}"')
            uids = d[0].split()
            found, archive = set(), []
            if uids:
                time.sleep(random.uniform(6, 10))
                _, meta = m.uid("FETCH", b",".join(uids), "(X-GM-LABELS BODY.PEEK[])")
                for part in meta:
                    if not isinstance(part, tuple):
                        continue
                    head = part[0].decode(errors="replace")
                    uid = re.search(r"UID (\d+)", head)
                    labels = re.search(r"X-GM-LABELS \((.*?)\)", head)
                    msg = em.message_from_bytes(part[1] or b"")
                    mid = (msg.get("Message-ID") or "").strip()
                    if not uid or not mid:
                        continue
                    found.add(mid)
                    if not (labels and "\\Inbox" in labels.group(1)):
                        not_in_inbox += 1
                        if not a.dry_run:
                            con.execute("insert or replace into archived_confirmations (msgid, done_at, result) "
                                        "values (?,?,?)", (mid, now, "not in inbox (left as it is)"))
                        continue
                    from email.header import decode_header, make_header
                    try:
                        subject = str(make_header(decode_header(msg.get("Subject", ""))))
                    except Exception:
                        subject = msg.get("Subject", "")
                    sender, subject = msg.get("From", ""), re.sub(r"\s+", " ", subject)
                    body = re.sub(r"\s+", " ", _body(msg))
                    v, by = ai.classify(sender, subject, body)
                    ok = bool(v) and v["kind"] in ("received", "rejected") and not v["action_needed"]
                    verdict = json.dumps(v) if v else "no AI answer"
                    log(f"  {'ARCHIVE' if ok else 'keep   '} {(v or {}).get('kind', '?'):8s} by {by:18s} | {subject[:70]}")
                    if ok:
                        archive.append((uid.group(1), mid, v["kind"], verdict, by))
                    else:
                        kept += 1
                        if not a.dry_run and v:       # decided: stays in the Inbox; no AI answer -> try again next run
                            con.execute("insert or replace into archived_confirmations values (?,?,?,?,?)",
                                        (mid, now, "kept in inbox", verdict, by))
            for mid, _ in chunk:
                if mid not in found:
                    not_found += 1
                    if not a.dry_run:
                        con.execute("insert or replace into archived_confirmations (msgid, done_at, result) "
                                    "values (?,?,?)", (mid, now, "not found in Gmail"))
            if archive and not a.dry_run:
                time.sleep(random.uniform(6, 10))
                uid_set = ",".join(u for u, *_ in archive)
                t1, _ = m.uid("STORE", uid_set, "+X-GM-LABELS", f"({LABEL})")
                t2, _ = m.uid("STORE", uid_set, "-X-GM-LABELS", "(\\Inbox)")
                if t1 == "OK" and t2 == "OK":
                    con.executemany("insert or replace into archived_confirmations values (?,?,?,?,?)",
                                    [(mid, now, f"labelled {LABEL} + archived ({kind})", verdict, by)
                                     for _, mid, kind, verdict, by in archive])
                else:
                    log(f"  STORE failed ({t1}/{t2}) for {len(archive)} mail(s); next run tries again")
                    archive = []
            n_recv += sum(1 for x in archive if x[2] == "received")
            n_rej += sum(1 for x in archive if x[2] == "rejected")
            con.commit()
    finally:
        try:
            m.logout()
        except Exception:
            pass
    verb = "would archive" if a.dry_run else "archived"
    log(f"{verb} {n_recv + n_rej} ({n_recv} received, {n_rej} rejections); kept in Inbox {kept}; "
        f"already out of the Inbox {not_in_inbox}; not found {not_found}; AI used {ai.used}")
    if n_recv + n_rej and not a.dry_run:
        try:
            from ntfy_gate import gate_send
            gate_send(f"Gmail: {n_recv + n_rej} job mails archived ({n_recv} received, {n_rej} rejections)",
                      f"Label {LABEL}. OK.", lambda *x: False)
        except Exception as e:
            log(f"  telegram: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
