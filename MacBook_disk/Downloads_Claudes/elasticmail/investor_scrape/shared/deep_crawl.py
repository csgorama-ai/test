"""Second pass on real investors / incubators (user, 2026-12-13: "maximum possible scraping"): visit each
organisation's OWN website (home + contact / about / team / people / partners / pitch / apply pages, up to 8 pages)
and save every address found there. Only organisations classified investor / incubator that still have no address on
their own domain are visited. Human pace: one site at a time, 6-15 s between page loads; a site that answers
429 / blocks is left alone.

    python3 deep_crawl.py                 # every country DB
    python3 deep_crawl.py India Germany   # only these
    python3 deep_crawl.py --status

New addresses go into the country DB's `emails` table (source_page = the page). Progress: table `deep_crawl`.
"""
from __future__ import annotations

import datetime as dt
import glob
import random
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "europe_company_scrape"))
from shared.email_crawl import extract_emails_from_html, USER_AGENT  # noqa: E402

PAGE_PAUSE = (6, 15)
MAX_PAGES = 8
LINK_WORDS = re.compile(r"contact|get-in-touch|reach|about|team|people|partners|our-team|leadership|founders|"
                        r"pitch|apply|submit|startups|founders|invest|portfolio|impressum|kontakt|imprint", re.I)
COMMON_PATHS = ["/contact", "/contact-us", "/about", "/team", "/our-team", "/people", "/about-us", "/apply"]


def root_url(website: str, domain: str) -> str:
    if domain:
        return f"https://{domain if '.' in domain else urlparse(website).netloc}"
    p = urlparse(website if website.startswith("http") else "https://" + website)
    return f"{p.scheme}://{p.netloc}"


def own(email: str, dom: str) -> bool:
    ed = email.split("@")[1]
    r = lambda x: ".".join(x.split(".")[-2:])
    return bool(dom) and (ed == dom or ed.endswith("." + dom) or r(ed) == r(dom))


def crawl(start: str, dom: str, log) -> tuple[set[str], int, str]:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    found, pages, queue, seen = {}, 0, [start], set()
    status = "ok"
    while queue and pages < MAX_PAGES:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        if pages:
            time.sleep(random.uniform(*PAGE_PAUSE))
        pages += 1
        try:
            r = s.get(url, timeout=15, allow_redirects=True)
        except Exception:
            continue
        if r.status_code == 429 or re.search(r"too many requests|access denied|attention required", r.text[:3000], re.I):
            status = "blocked"; log(f"     blocked at {url[:80]} - leaving this site"); break
        if r.status_code >= 400 or not r.text:
            continue
        html = r.text[:600_000]
        for e in extract_emails_from_html(html):
            if own(e, dom):
                found.setdefault(e, url)
        if pages == 1:
            soup = BeautifulSoup(html, "html.parser")
            links = []
            for a in soup.find_all("a", href=True):
                full = urljoin(r.url, a["href"]).split("#")[0]
                if urlparse(full).netloc.replace("www.", "") != urlparse(r.url).netloc.replace("www.", ""):
                    continue
                if LINK_WORDS.search(full) or LINK_WORDS.search(a.get_text(" ", strip=True)[:40]):
                    links.append(full)
            base = f"{urlparse(r.url).scheme}://{urlparse(r.url).netloc}"
            links += [base + p for p in COMMON_PATHS]
            for l in dict.fromkeys(links):
                if l not in seen:
                    queue.append(l)
            queue = queue[:MAX_PAGES * 2]
    return set(found.items()), pages, status


def run_db(db: str, log) -> tuple[int, int]:
    con = sqlite3.connect(db)
    con.execute("create table if not exists deep_crawl (company_id integer primary key, pages integer, found integer, status text, at text)")
    rows = con.execute("""select c.id, c.name, c.domain, c.website from companies c
            join classification k on k.company_id = c.id
            where k.class in ('investor','incubator') and c.id not in (select company_id from deep_crawl)""").fetchall()
    todo = []
    for cid, name, dom, web in rows:
        dom = re.sub(r"^www\.", "", (dom or "").lower())
        have = [e for (e,) in con.execute("select lower(email) from emails where company_id = ?", (cid,)) if own(e, dom)]
        if not have and dom:
            todo.append((cid, name, dom, web or ""))
    log(f"  {Path(db).parents[1].name}: {len(todo)} investor/incubator sites to visit")
    n_new = n_sites = 0
    for i, (cid, name, dom, web) in enumerate(todo, 1):
        start = root_url(web, dom)
        if i > 1:
            time.sleep(random.uniform(*PAGE_PAUSE))
        found, pages, status = crawl(start, dom, log)
        for e, page in found:
            con.execute("insert into emails (company_id, email, source_page, created_at) values (?, ?, ?, ?)",
                        (cid, e, page, dt.datetime.now().isoformat(timespec="seconds")))
        con.execute("insert or replace into deep_crawl values (?,?,?,?,?)",
                    (cid, pages, len(found), status, dt.datetime.now().isoformat(timespec="seconds")))
        con.commit()
        n_new += len(found); n_sites += bool(found)
        log(f"  [{i}/{len(todo)}] {name[:55]:55s} {dom:30s} pages={pages} new={len(found)}")
    return n_sites, n_new


def main() -> int:
    log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    dbs = sorted(glob.glob(str(ROOT / "*" / "data" / "investors_*.db")))
    if names:
        dbs = [d for d in dbs if Path(d).parents[1].name in names]
    if "--status" in sys.argv:
        for d in dbs:
            con = sqlite3.connect(f"file:{d}?mode=ro", uri=True)
            try:
                v, f = con.execute("select count(*), sum(found > 0) from deep_crawl").fetchone()
            except Exception:
                v, f = 0, 0
            print(f"{Path(d).parents[1].name:22s} visited {v}  with new address {f or 0}")
        return 0
    tot_s = tot_n = 0
    for d in dbs:
        s, n = run_db(d, log)
        tot_s += s; tot_n += n
    log(f"DONE: {tot_s} more organisations with an address on their own site, {tot_n} new addresses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
