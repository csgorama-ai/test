"""Pull open ADP Recruiting jobs (myjobs.adp.com/<site>/cx) that match config/search_terms.json
apply_title_keywords. No search engine.

1. Career sites: myjobs.adp.com/<site>/cx paths from the Internet Archive CDX index (public, no captcha)
   plus sites already in ATS/Survey/links_adp.txt. Cumulative in ADP/data/companies.txt.
2. Jobs: each site's job-listing page is opened in a headless browser; it calls ADP's public
   job-requisitions API with a page token (myjobstoken). That request is captured and re-issued with
   $top=500, so one call returns every open job of the site.
3. Output: ADP/data/pulled_jobs.jsonl (matching jobs + location) and ADP/data/links_pulled.txt
   (job-details URLs, newest first, already applied removed) for apply_adp_job.py --links-file.

Usage: python3 pull_adp_jobs.py [--skip-crawl] [--max-pages 20] [--max-sites 120]
Human pace (AGENTS.md section 3): one site at a time, 6-15 s between page loads / API reads; stops when blocked.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
COMPANIES = DATA / "companies.txt"
DONE_SITES = DATA / "sites_read.json"          # site -> last read time + job count (oldest re-read first)
PULLED = DATA / "pulled_jobs.jsonl"
LINKS = DATA / "links_pulled.txt"
RESULTS = DATA / "apply_results.jsonl"
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ATS))
from shared.human import pause, check_block, SiteBlocked  # noqa: E402  human-speed rule (AGENTS.md section 3)
from shared.dns_pin import ADP_HOSTS, chrome_dns_args  # noqa: E402  router DNS workaround
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
SITE_RE = re.compile(r"myjobs\.adp\.com/([A-Za-z0-9_-]+)/cx", re.I)
NOT_SITE = {"public", "apply", "static", "assets", "api"}


def log(*a):
    print(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a), flush=True)


def title_ok(title: str) -> bool:
    t = title.lower()
    inc = [k.lower() for k in ST.get("apply_title_keywords", [])]
    exc = [k.lower() for k in ST.get("apply_title_exclude", [])]
    return (not inc or any(k in t for k in inc)) and not any(k in t for k in exc)


# ------------------------------------------------------------------ 1. career sites
def get(url: str, timeout: int = 180) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def wayback_sites(max_pages: int) -> set[str]:
    """Internet Archive CDX index of myjobs.adp.com/, 20000 URLs per request, paged with resumeKey."""
    found: set[str] = set()
    resume = ""
    for p in range(max_pages):
        url = ("https://web.archive.org/cdx/search/cdx?url=myjobs.adp.com/&matchType=prefix&fl=original"
               "&collapse=urlkey&from=2025&limit=20000&showResumeKey=true")
        if resume:
            url += "&resumeKey=" + urllib.parse.quote(resume)
        txt = None
        for attempt in range(4):
            try:
                txt = get(url)
                break
            except Exception as e:
                log(f"  wayback page {p + 1} retry {attempt + 1}:", type(e).__name__); time.sleep(30)
        if txt is None:
            break
        lines = txt.strip().splitlines()
        resume = lines[-1].strip() if len(lines) >= 2 and lines[-2].strip() == "" else ""
        before = len(found)
        found |= {m.lower() for m in SITE_RE.findall(txt)} - NOT_SITE
        log(f"  wayback page {p + 1}: +{len(found) - before} -> {len(found)} sites")
        save_companies(load_companies() | found)
        if not resume:
            break
        pause("between_pages")             # human speed (settings.json human_pace)
    return found


def load_companies() -> set[str]:
    s = set()
    if COMPANIES.exists():
        s |= {l.strip() for l in COMPANIES.read_text(encoding="utf-8").splitlines() if l.strip()}
    links = ATS / "Survey" / "links_adp.txt"
    if links.exists():
        s |= {m.lower() for m in SITE_RE.findall(links.read_text(encoding="utf-8"))}
    return s - NOT_SITE


def save_companies(s: set[str]):
    COMPANIES.write_text("\n".join(sorted(s)) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ 2. jobs per site
def site_jobs(pg, site: str) -> list[dict] | None:
    """All open jobs of one career site, or None when the site has no job board / did not load."""
    cap = {}

    def on_req(r):
        if "job-requisitions/apply-custom-filters" in r.url and "url" not in cap:
            cap["url"], cap["headers"] = r.url, r.headers

    pg.on("request", on_req)
    try:
        pg.goto(f"https://myjobs.adp.com/{site}/cx/job-listing", wait_until="domcontentloaded", timeout=45000)
        for _ in range(20):
            if "url" in cap:
                break
            pg.wait_for_timeout(1000)
    except Exception:
        pass
    finally:
        pg.remove_listener("request", on_req)
    if "url" not in cap:
        check_block(pg.locator("body").inner_text()[:2000] if pg.url else "", "adp.com")
        return None
    pause("between_pages")                  # human speed between the page and its API read
    url = re.sub(r"\$top=\d+", "$top=500", cap["url"])
    hdr = {k: v for k, v in cap["headers"].items() if k.lower() in ("rolecode", "myjobstoken", "referer", "accept")}
    try:
        r = pg.request.get(url, headers=hdr, timeout=45000)
        data = r.json()
    except Exception:
        return None
    out = []
    for j in data.get("jobRequisitions", []):
        title = j.get("publishedJobTitle") or j.get("jobTitle") or ""
        locs = j.get("requisitionLocations") or []
        addr = (locs[0].get("address") if locs else {}) or {}
        country = ((addr.get("country") or {}).get("longName") or "")
        city = addr.get("cityName") or ""
        req = j.get("reqId") or ""
        out.append({"site": site, "title": title.strip(), "reqId": req,
                    "url": f"https://myjobs.adp.com/{site}/cx/job-details?reqId={req}",
                    "posted": j.get("postingDate") or "", "country": country, "city": city,
                    "match": title_ok(title)})
    return out


def applied_urls() -> set[str]:
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") == "applied":
                done.add(r["job"])
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-crawl", action="store_true", help="only read sites already in data/companies.txt")
    ap.add_argument("--max-pages", type=int, default=20, help="Internet Archive pages of 20000 URLs")
    ap.add_argument("--max-sites", type=int, default=120,
                    help="read at most N sites this run, oldest first (human pace: ~60 min per 120)")
    a = ap.parse_args()

    sites = load_companies()
    log(f"{len(sites)} ADP career sites already known")
    if not a.skip_crawl:
        sites |= wayback_sites(a.max_pages)
        save_companies(sites)
    read = json.loads(DONE_SITES.read_text(encoding="utf-8")) if DONE_SITES.exists() else {}
    order = sorted(sites, key=lambda s: (read.get(s, {}).get("at", ""), s))   # never-read / oldest first
    if a.max_sites:
        order = order[:a.max_sites]
    log(f"{len(sites)} sites; reading {len(order)} job boards")

    old = {}
    if PULLED.exists():
        for l in PULLED.read_text(encoding="utf-8").splitlines():
            try:
                j = json.loads(l); old[j["url"]] = j
            except Exception:
                pass
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=chrome_dns_args(ADP_HOSTS))
        pg = b.new_context(user_agent=UA["User-Agent"]).new_page()
        for i, site in enumerate(order, 1):
            if i > 1:
                pause("between_pages")              # human speed between career sites
            try:
                js = site_jobs(pg, site)
            except SiteBlocked:
                log("  ADP rate-limited us: stopping the job pull now (45 min block)")
                break
            read[site] = {"at": stamp, "jobs": -1 if js is None else len(js)}
            if js is not None:
                for u in [u for u, j in old.items() if j["site"] == site]:
                    del old[u]                                    # closed jobs drop out
                for j in js:
                    if j["match"]:
                        old[j["url"]] = {**j, "pulled": stamp}
            if i % 25 == 0 or i == len(order):
                DONE_SITES.write_text(json.dumps(read, indent=0), encoding="utf-8")
                log(f"  {i}/{len(order)} sites read, {len(old)} matching jobs")
        b.close()
    jobs = sorted(old.values(), key=lambda j: j.get("posted", ""), reverse=True)
    with open(PULLED, "w", encoding="utf-8") as f:
        for j in jobs:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    done = applied_urls()
    links = [j["url"] for j in jobs if j["url"] not in done]
    LINKS.write_text("\n".join(dict.fromkeys(links)) + ("\n" if links else ""), encoding="utf-8")
    india = sum("india" in (j.get("country") or "").lower() for j in jobs)
    log(f"DONE: {len(jobs)} matching jobs (India {india}); {len(links)} new links -> {LINKS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
