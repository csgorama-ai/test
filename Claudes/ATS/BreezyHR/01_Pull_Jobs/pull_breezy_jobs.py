"""Pull open Breezy HR jobs that match config/search_terms.json apply_title_keywords (no search engine).

1. Company list: <slug>.breezy.hr host names from the Internet Archive CDX index (public, no captcha;
   optionally the Common Crawl index too), plus companies already in ATS/Survey/links_breezy.txt.
   Cumulative in BreezyHR/data/companies.txt.
2. Jobs: every company publishes its open positions at https://<slug>.breezy.hr/json.
3. Output: BreezyHR/data/pulled_jobs.jsonl (all matching jobs, with location) and
   BreezyHR/data/links_pulled.txt (job URLs, newest first, already-applied removed) for
   apply_breezy_job.py --links-file.

Usage: python3 pull_breezy_jobs.py [--since-year 2026] [--max-pages 200] [--skip-crawl] [--max-companies 250]
Human pace (AGENTS.md section 3): one request at a time, 6-15 s apart; stops on HTTP 429.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
COMPANIES = DATA / "companies.txt"
PULLED = DATA / "pulled_jobs.jsonl"
LINKS = DATA / "links_pulled.txt"
RESULTS = DATA / "apply_results.jsonl"
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ATS))
from shared.human import pause, check_block, SiteBlocked  # noqa: E402  human-speed rule (AGENTS.md section 3)
READ = DATA / "companies_read.json"         # company -> last time its job list was read (oldest first)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
NOT_COMPANY = {"www", "app", "api", "help", "marketing", "blog", "developer", "developers", "status", "assets",
               "attachments", "support", "docs", "go", "info", "mail", "careers", "jobs", "static", "cdn"}
HOST_RE = re.compile(r"https?://([a-z0-9][a-z0-9-]*)\.breezy\.hr", re.I)


def log(*a):
    print(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a), flush=True)


def get(url: str, timeout: int = 60) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def title_ok(title: str) -> bool:
    t = title.lower()
    inc = [k.lower() for k in ST.get("apply_title_keywords", [])]
    exc = [k.lower() for k in ST.get("apply_title_exclude", [])]
    return (not inc or any(k in t for k in inc)) and not any(k in t for k in exc)


# ------------------------------------------------------------------ 1. companies
def crawl_ids(n: int) -> list[str]:
    for attempt in range(3):
        try:
            return [c["id"] for c in json.loads(get("https://index.commoncrawl.org/collinfo.json"))][:n]
        except Exception as e:
            log("  collinfo retry:", type(e).__name__); time.sleep(10)
    return []


def cc_pages(crawl: str) -> int:
    for attempt in range(4):
        try:
            return int(json.loads(get(f"https://index.commoncrawl.org/{crawl}-index?url=*.breezy.hr"
                                      f"&output=json&showNumPages=true", 120))["pages"])
        except Exception as e:
            log(f"  {crawl} page count retry {attempt + 1}:", type(e).__name__); time.sleep(20)
    return 0


def cc_companies(crawl: str) -> set[str]:
    found: set[str] = set()
    pages = cc_pages(crawl)
    log(f"{crawl}: {pages} index page(s)")
    for p in range(pages):
        for attempt in range(4):
            try:
                txt = get(f"https://index.commoncrawl.org/{crawl}-index?url=*.breezy.hr&output=json&fl=url&page={p}",
                          180)
                new = {m.lower() for m in HOST_RE.findall(txt)} - NOT_COMPANY
                found |= new
                log(f"  page {p + 1}/{pages}: +{len(new)} -> {len(found)} companies")
                break
            except Exception as e:
                log(f"  page {p + 1} retry {attempt + 1}:", type(e).__name__); time.sleep(20)
        pause("between_pages")   # human speed (settings.json human_pace)
    return found


def wayback_companies(since_year: int, max_pages: int) -> set[str]:
    """Internet Archive CDX index of *.breezy.hr, 5000 URLs per request, paged with resumeKey.
    Used because the Common Crawl index often answers 504 for wildcard-domain queries."""
    found: set[str] = set()
    resume = ""
    for p in range(max_pages):
        url = (f"https://web.archive.org/cdx/search/cdx?url=*.breezy.hr&fl=original&collapse=urlkey"
               f"&from={since_year}&limit=5000&showResumeKey=true")
        if resume:
            url += "&resumeKey=" + urllib.parse.quote(resume)
        txt = None
        for attempt in range(4):
            try:
                txt = get(url, 180)
                break
            except Exception as e:
                log(f"  wayback page {p + 1} retry {attempt + 1}:", type(e).__name__); time.sleep(20)
        if txt is None:
            break
        lines = txt.strip().splitlines()
        # with showResumeKey the last line is the key, after one blank line
        resume = lines[-1].strip() if len(lines) >= 2 and lines[-2].strip() == "" else ""
        new = {m.lower() for m in HOST_RE.findall(txt)} - NOT_COMPANY
        before = len(found)
        found |= new
        log(f"  wayback page {p + 1}: +{len(found) - before} -> {len(found)} companies")
        if p % 5 == 4:
            save_companies(load_companies() | found)
        if not resume:
            break
        pause("between_pages")   # human speed (settings.json human_pace)
    return found


def load_companies() -> set[str]:
    s = set()
    if COMPANIES.exists():
        s |= {l.strip() for l in COMPANIES.read_text(encoding="utf-8").splitlines() if l.strip()}
    links = ATS / "Survey" / "links_breezy.txt"
    if links.exists():
        s |= {m.lower() for m in HOST_RE.findall(links.read_text(encoding="utf-8"))}
    return s - NOT_COMPANY


def save_companies(s: set[str]):
    COMPANIES.write_text("\n".join(sorted(s)) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ 2. jobs
def company_jobs(slug: str) -> list[dict] | None:
    """Matching open jobs of one company; None when the read failed (old jobs are then kept)."""
    try:
        data = json.loads(get(f"https://{slug}.breezy.hr/json", 30))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            check_block("429 too many requests", "breezy.hr", log)
        return [] if e.code == 404 else None
    except Exception:
        return None
    out = []
    for j in data if isinstance(data, list) else []:
        name = j.get("name") or ""
        if not title_ok(name):
            continue
        loc = j.get("location") or {}
        out.append({"company": slug, "title": name, "url": j.get("url"),
                    "published": j.get("published_date", ""),
                    "country": ((loc.get("country") or {}).get("name") or ""),
                    "city": loc.get("city") or "", "remote": bool(loc.get("is_remote")),
                    "type": (j.get("type") or {}).get("name", "")})
    return out


def applied_urls() -> set[str]:
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") in ("applied", "needs_review") and r.get("live"):
                done.add(r["job"].split("?")[0].rstrip("/"))
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawls", type=int, default=0, help="also read N recent Common Crawl indexes (often 504)")
    ap.add_argument("--since-year", type=int, default=2026, help="Internet Archive captures from this year")
    ap.add_argument("--max-pages", type=int, default=200, help="Internet Archive pages of 5000 URLs")
    ap.add_argument("--skip-crawl", action="store_true", help="only re-read jobs of companies already saved")
    ap.add_argument("--max-companies", type=int, default=250,
                    help="read this many job lists per run, least recently read first (human pace: ~45 min)")
    a = ap.parse_args()

    companies = load_companies()
    log(f"{len(companies)} companies already known")
    if not a.skip_crawl:
        companies |= wayback_companies(a.since_year, a.max_pages)
        save_companies(companies)
        if a.crawls:
            for crawl in crawl_ids(a.crawls):
                companies |= cc_companies(crawl)
                save_companies(companies)   # keep progress even if a later crawl fails
    save_companies(companies)
    read = json.loads(READ.read_text(encoding="utf-8")) if READ.exists() else {}
    order = sorted(companies, key=lambda c: (read.get(c, ""), c))[:a.max_companies]
    log(f"{len(companies)} companies; reading {len(order)} job lists one at a time (human pace)")
    old: dict[str, dict] = {}                          # url -> job, from earlier runs
    if PULLED.exists():
        for l in PULLED.read_text(encoding="utf-8").splitlines():
            try:
                j = json.loads(l); old[j["url"]] = j
            except Exception:
                pass
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    for i, slug in enumerate(order, 1):
        try:
            js = company_jobs(slug)
        except SiteBlocked:
            log("  Breezy rate-limited us: stopping the job pull now (45 min block)")
            break
        if js is not None:
            for u in [u for u, j in old.items() if j.get("company") == slug]:
                del old[u]                              # closed jobs drop out
            for j in js:
                old[j["url"]] = {**j, "pulled": stamp}
            read[slug] = stamp
        if i % 25 == 0 or i == len(order):
            READ.write_text(json.dumps(read), encoding="utf-8")
            log(f"  {i}/{len(order)} companies read, {len(old)} matching jobs in total")
        if i < len(order):
            pause("between_pages")                      # human speed between API reads
    READ.write_text(json.dumps(read), encoding="utf-8")
    jobs = sorted(old.values(), key=lambda j: j.get("published", ""), reverse=True)
    with open(PULLED, "w", encoding="utf-8") as f:
        for j in jobs:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    done = applied_urls()
    links = [j["url"] for j in jobs if j["url"] and j["url"].split("?")[0].rstrip("/") not in done]
    LINKS.write_text("\n".join(dict.fromkeys(links)) + "\n", encoding="utf-8")
    india = sum("india" in j["country"].lower() for j in jobs)
    remote = sum(j["remote"] for j in jobs)
    log(f"DONE: {len(jobs)} matching jobs from {len(companies)} companies "
        f"(India {india}, remote {remote}); {len(links)} new links -> {LINKS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
