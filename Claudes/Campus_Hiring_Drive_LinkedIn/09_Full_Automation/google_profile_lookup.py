#!/usr/bin/env python3
"""Campus Script 9, step 1b (user 2027-01-01): the company (and location) of corporate posters, read from GOOGLE.

LinkedIn shows logged-out visitors a sign-up page instead of most profiles, so the profile is not opened. Google's
result for the profile already says it: title "Name - Job title - Company | LinkedIn", snippet "Experience: Company ·
Location: City, State, India". This step searches Google for each profile link and keeps that title + snippet.
Approximate is fine (user): the company is the last part of the title before "| LinkedIn", else "Experience: ...".

Who: corporate posters still without a company, and posters whose country is Unknown (csv/profile_targets.txt,
written by run_full_automation.py). At most CAMPUS_GOOGLE_PROFILE_MAX (default 20) per run, 45-90 s apart, on the
hotspot like the post searches. Same Edge + CAPTCHA handling as search_unattended.py; a block stops this step.
Cache: data/profile_lookup.db (each profile is looked up once).
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import search_unattended as su          # noqa: E402  (its Edge, page checks and log)

ROOT = HERE.parent
DB = ROOT / "data" / "profile_lookup.db"
TARGETS = ROOT / "csv" / "profile_targets.txt"
MAX = int(os.environ.get("CAMPUS_GOOGLE_PROFILE_MAX", "20"))
GAP = (45, 90)
log = su.log

RESULT_JS = r"""
const want = arguments[0].toLowerCase();
for (const a of document.querySelectorAll('a[href]')) {
  const h = (a.href || '').toLowerCase();
  if (!h.includes('linkedin.com/in/' + want)) continue;
  const h3 = a.querySelector('h3'); if (!h3) continue;
  const box = a.closest('div.MjjYud, div.g, div[data-hveid], div[data-rpos]');
  const sn = box ? (box.querySelector('.VwiC3b') || box) : null;
  return {title: (h3.innerText || '').trim(), snippet: sn ? (sn.innerText || '').trim().slice(0, 600) : ''};
}
return null;"""


# 2027-01-01: Script 07's classify() calls a page "results" only when it has linkedin.com/POSTS/ links. A profile search
# shows linkedin.com/IN/ links, so it never matched and every lookup timed out. Here: a finished Google page with
# organic result titles counts as results too (CAPTCHA / consent / "no results" are still judged by classify()).
READY_JS = ("return document.readyState === 'complete' && "
            "!!document.querySelector('#rso h3, #search h3, #search a[href*=\"linkedin.com/in/\"]');")


def wait_profile_page(s) -> str:
    """results / soft_block / captcha / timeout"""
    c7 = su.c7
    start, consent_tries, saw_captcha = time.time(), 0, False
    while True:
        info = c7.page_info(s.driver)
        kind = c7.classify(info)
        if kind == "unknown":
            try:
                if s.driver.execute_script(READY_JS):
                    kind = "results"
            except Exception:  # noqa: BLE001
                pass
        if kind == "captcha" and not saw_captcha:
            saw_captcha = True
            log(f"   Google CAPTCHA shown - waiting up to {su.CAPTCHA_WAIT}s for it to clear")
        if kind in ("results", "soft_block"):
            if saw_captcha:
                log("   CAPTCHA cleared - carrying on")
            return kind
        if kind == "consent" and consent_tries < 3:
            consent_tries += 1
            try:
                s.driver.execute_script(su.CONSENT_JS)
            except Exception:  # noqa: BLE001
                pass
        limit = su.CAPTCHA_WAIT if kind == "captcha" else su.RESULT_WAIT
        if time.time() - start > limit:
            return "captcha" if kind == "captcha" else "timeout"
        time.sleep(2)


def db() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.execute("create table if not exists profiles (slug text primary key, title text, snippet text, company text, "
              "location text, status text, looked_at text)")
    c.commit()
    return c


def parse(title: str, snippet: str) -> tuple[str, str]:
    """(company, location) - best effort."""
    company = ""
    t = re.sub(r"\s*[|·]\s*LinkedIn.*$", "", title or "", flags=re.I).strip()
    t = re.sub(r"\s*(\.\.\.|…)\s*$", "", t)                  # Google cuts long titles with "..."
    parts = [p.strip() for p in re.split(r"\s[-–]\s", t) if p.strip()]
    if len(parts) >= 3:
        company = parts[-1]
    elif len(parts) == 2:
        # 2027-01-01: two-part titles - "Name - @ Company | ...", "Name - Role at Company", "Name - Role, Company"
        p = parts[1]
        m = re.search(r"(?:^|\s)@\s*(.+)$", p) or re.search(r"\bat\s+(.+)$", p, re.I)
        if m:
            company = m.group(1)
        elif "," in p:
            company = p.split(",", 1)[1]
    company = re.split(r"\s+\|\s+", company)[0].strip(" .,;|")     # "Ctep consulting | Campus Drives" -> first part
    if len(parts) == 2 and "," in company and re.search(r"(\.\.\.|…)\s*$", title or ""):
        company = company.split(",")[0].strip()                     # cut title "at Cargoclave, IIT ..." -> Cargoclave
    if not company:   # headline in the snippet "CEO & Co-Founder @ InCruiter · Experience: ..." = the current company
        m = re.search(r"(?:^|\s)@\s*([^·|,\n]{2,80})", (snippet or "").split("Experience:")[0])
        if m:
            company = m.group(1).strip(" .")
    m = re.search(r"Experience:\s*([^·\n]+)", snippet or "")
    if m and (not company or re.search(r"\b(india|pradesh|area|,)\b", company, re.I)):
        company = m.group(1).strip()
    if not company:   # snippet "... HR Executive at Money Moxie Consulting Pvt. Ltd., she ..."
        m = re.search(r"\b(?:at|@)\s+([A-Z][\w&'\- ]{1,60}?(?:\s(?:Pvt\.?\s?Ltd\.?|Private Limited|Ltd\.?|Limited|"
                      r"LLP|Inc\.?))?)(?=\s*[,;|\n(]|\.\s|$)", snippet or "")
        if m:
            company = m.group(1).strip()
    if not company:   # "Currently, I lead Talent Acquisition for Reliance Jio in Uttarakhand"
        m = re.search(r"\b(?:I|currently)\s+(?:work|lead|head|manage)\b[^.]{0,40}?\b(?:for|at|with)\s+"
                      r"([A-Z][\w&'\-]*(?:\s+[A-Z][\w&'\-]*){0,4})", snippet or "")
        if m:
            company = m.group(1).strip()
    loc = ""
    m = re.search(r"Location:\s*([^·\n]+)", snippet or "")
    if m:
        loc = m.group(1).strip()
    elif re.search(r"\b(india|bengaluru|bangalore|mumbai|delhi|pune|hyderabad|chennai|kolkata|noida|gurugram)\b",
                   snippet or "", re.I):
        loc = "India"
    if re.search(r"professional profile|^\W*$", company, re.I):
        company = ""
    return company[:100], loc[:100]


def reparse() -> int:
    """2027-01-01: apply parse() again to the stored Google titles / snippets (no Google request)."""
    con = db()
    rows = list(con.execute("select slug, title, snippet, company, location from profiles"))
    changed = 0
    for slug, title, snippet, old_c, old_l in rows:
        company, loc = parse(title or "", snippet or "")
        if (company, loc) != (old_c or "", old_l or ""):
            con.execute("update profiles set company=?, location=? where slug=?", (company, loc, slug))
            changed += 1
            print(f"  {slug}: company {old_c or '-'} -> {company or '-'} | location {old_l or '-'} -> {loc or '-'}")
    con.commit()
    print(f"re-parsed {len(rows)} stored profile(s), {changed} changed")
    return 0


def main() -> int:
    if "--reparse" in sys.argv:
        return reparse()
    if not TARGETS.exists():
        log("profile lookup: no targets file - nothing to do")
        return 0
    slugs = []
    for line in TARGETS.read_text(encoding="utf-8").splitlines():
        m = re.search(r"linkedin\.com/in/([^/?#\s]+)", line)
        if m:
            slugs.append(m.group(1).strip("/"))
    con = db()
    done = {r[0] for r in con.execute("select slug from profiles where status in ('found', 'no result')")}
    todo = [s for s in dict.fromkeys(slugs) if s not in done][:MAX]
    log(f"profile lookup on Google: {len(todo)} of {len(slugs)} profile(s) this run (max {MAX})")
    if not todo:
        return 0
    try:
        until = float(su.COOLDOWN_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        until = 0.0
    if time.time() < until:
        log("   Google cool-down after a block - profile lookup skipped this run")
        return 0
    s = su.Searcher([], None, dt.date.today(), dt.date.today())
    s.start()
    found = 0
    try:
        for n, slug in enumerate(todo, 1):
            if n > 1:
                time.sleep(random.uniform(*GAP))
            log(f"[profile {n}/{len(todo)}] {slug}")
            s.load("https://www.google.com/search?q=" + quote_plus(f"linkedin.com/in/{slug}"))
            kind = wait_profile_page(s)
            if kind not in ("results", "soft_block"):
                log(f"   Google {kind} - profile lookup stopped for this run")
                break
            time.sleep(random.uniform(2, 4))
            r = s.driver.execute_script(RESULT_JS, slug.lower()) or {}
            company, loc = parse(r.get("title", ""), r.get("snippet", ""))
            status = "found" if r else "no result"
            found += bool(company)
            con.execute("insert or replace into profiles values (?,?,?,?,?,?,?)",
                        (slug, r.get("title", ""), r.get("snippet", ""), company, loc, status,
                         dt.datetime.now().isoformat(timespec="seconds")))
            con.commit()
            log(f"   company: {company or '-'} | location: {loc or '-'}")
    finally:
        try:
            s.close_browser()
        except Exception:  # noqa: BLE001
            pass
    log(f"profile lookup done: company found for {found} of {len(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
