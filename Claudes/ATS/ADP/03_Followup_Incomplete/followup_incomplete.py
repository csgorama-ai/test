"""Finish ADP applications that ADP reports as incomplete.

ADP emails "Additional Information Needed ... Our records show that your profile is incomplete" (from
jobs@adp.com) when an application was started but not submitted. This script reads those emails from
Gmail (read-only IMAP, shared/otp.py credentials), matches each to the job by requisition number / title
(ADP/data/apply_results.jsonl and pulled_jobs.jsonl), skips jobs already submitted AFTER the email, and
writes the rest to ADP/data/links_incomplete.txt. Then it runs apply_adp_job.py on them (ADP resumes the
saved application).

2026-12-13: each job page is read first (shared/eligibility.py); jobs Sandeep is not eligible for (location, visa,
citizenship, clearance) or that are not relevant are left unfinished and reported once on Telegram.
Usage: python3 followup_incomplete.py [--days 7] [--live] [--list-only] [--no-eligibility]
"""
from __future__ import annotations

import argparse
import email as em
import html
import imaplib
import json
import re
import subprocess
import sys
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
from shared.otp import _creds  # noqa: E402

RESULTS = ROOT / "data" / "apply_results.jsonl"
PULLED = ROOT / "data" / "pulled_jobs.jsonl"
OUT = ROOT / "data" / "links_incomplete.txt"


def incomplete_emails(days: int) -> list[dict]:
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(addr, pw)
    m.select('"[Gmail]/All Mail"', readonly=True)
    # 2026-12-12: all ADP wordings ("profile is incomplete", "Additional Information Needed", "More information is required")
    q = (f'newer_than:{days}d from:adp.com ("profile is incomplete" OR "Additional Information Needed" OR '
         f'"More information is required" OR "complete your application")')
    _, d = m.search(None, "X-GM-RAW", '"' + q.replace('"', '\\"') + '"')
    out = []
    for i in d[0].split():
        _, raw = m.fetch(i, "(BODY.PEEK[])")
        msg = em.message_from_bytes(raw[0][1])
        h = ""
        for part in msg.walk():
            if part.get_content_type() in ("text/html", "text/plain"):
                h = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
                if part.get_content_type() == "text/html":
                    break
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))
        ref = re.search(r"Re:\s*([^\s]+?)\s*-\s*(.+?)\s+(Dear|Our records)", text)
        links = re.findall(r'https://myjobs\.adp\.com/([A-Za-z0-9_-]+)/', h)
        try:
            ts = parsedate_to_datetime(msg["Date"]).timestamp()
        except Exception:
            ts = 0
        title = ref.group(2).strip(" -") if ref else ""
        subj = re.sub(r"\s+", " ", msg["Subject"] or "")
        if not title:   # "...for the Position of ATX-1557 - Manufacturing Engineering Manager" / "for the X (#26-6349) position"
            m2 = re.search(r"for the Position of\s+\S+\s+-\s+(.+)$", subj, re.I) or \
                 re.search(r"considered for the (.+?)(?:\s*\(#?[\w-]+\))?\s+(?:position|role)\b", text, re.I) or \
                 re.search(r"for the position (.+?)\.\s", text, re.I)
            title = m2.group(1).strip(" -") if m2 else ""
        out.append({"req": ref.group(1) if ref else "", "title": title,
                    "site": links[0].lower() if links else "", "from": msg["From"] or "", "ts": ts,
                    "subject": re.sub(r"\s+", " ", msg["Subject"] or "")})
    m.logout()
    return out


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    ap.add_argument("--no-eligibility", action="store_true", help="skip the job-page eligibility check")
    a = ap.parse_args()
    import datetime as dt
    results = [json.loads(l) for l in RESULTS.read_text(encoding="utf-8").splitlines() if l.strip()] if RESULTS.exists() else []
    pulled = [json.loads(l) for l in PULLED.read_text(encoding="utf-8").splitlines() if l.strip()] if PULLED.exists() else []
    known = {}                                            # normalised title -> [job urls]
    for r in results:
        known.setdefault(norm(r.get("title")), set()).add(r["job"])
    for j in pulled:
        known.setdefault(norm(j.get("title")), set()).add(j["url"])
    todo = []
    _titles = {}
    for e in incomplete_emails(a.days):
        if not norm(e["title"]):                          # never match every untitled job
            print(f"  ? title not found in: {e['subject'][:90]}")
            continue
        urls = sorted(known.get(norm(e["title"]), set()))
        if e["site"]:
            urls = [u for u in urls if f"/{e['site']}/" in u.lower()] or urls
        if not urls:
            print(f"  ? no job found for: {e['subject'][:90]}")
            continue
        for u in urls:
            done_after = any(r["job"] == u and r.get("status") == "applied" and
                             dt.datetime.fromisoformat(r.get("finished", "1970-01-01T00:00:00")).timestamp() > e["ts"]
                             for r in results)
            print(f"  {'already submitted' if done_after else 'TO FINISH':17} {e['title'][:60]} | {u[-60:]}")
            if not done_after:
                todo.append(u)
                _titles[u] = e["title"]
    todo = list(dict.fromkeys(todo))
    # 2026-12-12: never finish applications whose title is now excluded (medical / clinical / construction ...)
    import importlib.util as _ilu
    _s = _ilu.spec_from_file_location("pull_adp_jobs", ROOT / "01_Pull_Jobs" / "pull_adp_jobs.py")
    _m = _ilu.module_from_spec(_s); _s.loader.exec_module(_m)
    dropped = [u for u in todo if _titles.get(u) and not _m.title_ok(_titles[u])]
    if dropped:
        print(f"  {len(dropped)} not relevant any more (title filter) - left unfinished: "
              + "; ".join(_titles[u][:40] for u in dropped))
    todo = [u for u in todo if u not in dropped]
    # 2026-12-13 user: before spending any time on an incomplete application, read the job page and check that
    # Sandeep is eligible (India / Gulf / remote open to India; no citizenship, clearance or no-sponsorship
    # condition) and that the job is relevant. Not eligible -> left unfinished + ONE Telegram (each job once).
    if todo and not a.no_eligibility:
        from shared import eligibility as E
        loc = {j["url"]: f"{j.get('city', '')}, {j.get('country', '')}".strip(", ") for j in pulled}
        meta = {u: {"title": _titles.get(u, ""), "company": (re.search(r"adp\.com/([^/]+)/", u) or [None, ""])[1],
                    "location": loc.get(u, "")} for u in todo}
        verdicts = E.check_urls(todo, meta)
        bad = [u for u in todo if verdicts.get(u, {}).get("verdict") == "not_eligible"]
        for u in todo:
            print(f"  eligibility {verdicts.get(u, {}).get('verdict', '?'):13} {_titles.get(u, '')[:50]}")
        todo = [u for u in todo if u not in bad]
        new_bad = [u for u in bad if not verdicts[u].get("notified")]
        if new_bad:
            msg = ("ADP asked for more information on these, but they are NOT worth your time (left unfinished):\n\n"
                   + "\n\n".join(E.line(verdicts[u]) for u in new_bad))
            try:
                sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
                from ntfy_gate import _telegram
                _telegram(f"ADP incomplete: {len(new_bad)} not eligible / not relevant", msg[:3800])
                c = E._load()
                for u in new_bad:
                    c.setdefault(u, {})["notified"] = True
                E._save(c)
            except Exception as e:
                print("  telegram failed:", e)
    OUT.write_text("\n".join(todo) + ("\n" if todo else ""), encoding="utf-8")
    print(f"{len(todo)} incomplete ADP application(s) -> {OUT}")
    if todo and not a.list_only:
        cmd = [sys.executable, "-u", str(ROOT / "02_Apply_Jobs" / "apply_adp_job.py"), "--links-file", str(OUT),
               "--max", str(len(todo)), "--retry", "--hard-stop-minutes", str(a.hard_stop_minutes)] + \
            (["--live"] if a.live else [])
        return subprocess.call(cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
