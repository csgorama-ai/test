"""Pull open jobs from SAP SuccessFactors career sites (Recruiting Marketing pages: <host>/search/?q=...; job
links /job/<slug>/<id>/). No public job API; the search page lists 25 jobs per page in plain HTML.
1. Companies: SuccessFactors/config/companies.txt (one host per line, # = comment). A host is checked once for the
   SuccessFactors search page; the result is kept in data/companies.json.
2. For each SuccessFactors company and each search title in config/search_terms.json "titles": one search page
   (plain HTTP GET, human pace 6-15 s). Titles are filtered with apply_title_keywords / apply_title_exclude.
3. Output: data/links_pulled.txt (job URLs of open matching jobs, already-applied removed) for the apply script's
   --links-file, and data/pulled_jobs.jsonl (title, company, location, URL, checked time).
Usage: python3 SuccessFactors/01_Pull_Jobs/pull_sf_jobs.py [--max-companies 60] [--pages 1]
Human pace (AGENTS.md section 3): one request at a time; HTTP 429 or a block page stops that site (45 min pause).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
from shared.human import pause, check_block, site_blocked, SiteBlocked  # noqa: E402
from shared.guest_answers import title_ok, ST  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
DATA = ROOT / "data"
COMPANIES_TXT = ROOT / "config" / "companies.txt"
COMPANIES_JSON = DATA / "companies.json"
RESULTS = DATA / "apply_results.jsonl"
ROW_RE = re.compile(r'class="jobTitle-link[^"]*" href="(/job/[^"]+)"[^>]*>([^<]+)</a>(.*?)(?=class="jobTitle-link|</tbody>|$)', re.S)
LOC_RE = re.compile(r'<span class="jobLocation">\s*([^<]+?)\s*</span>', re.S)


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def get(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, str(e)


def rows(page: str) -> list[tuple[str, str, str]]:
    """[(job path, title, location)] from one search page (each job appears twice: desktop + mobile row)."""
    out, seen = [], set()
    for path, title, rest in ROW_RE.findall(page or ""):
        if path in seen:
            continue
        seen.add(path)
        m = LOC_RE.search(rest)
        out.append((path, html.unescape(title).strip(), html.unescape(m.group(1)).strip() if m else ""))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-companies", type=int, default=60)
    ap.add_argument("--pages", type=int, default=1, help="result pages (25 jobs each) per search title")
    a = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    hosts = [l.split("#")[0].strip().lower() for l in COMPANIES_TXT.read_text(encoding="utf-8").splitlines()]
    hosts = [h for h in dict.fromkeys(hosts) if h]
    known = json.loads(COMPANIES_JSON.read_text(encoding="utf-8")) if COMPANIES_JSON.exists() else {}
    applied = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("status") == "applied":
                applied.add(r["job"].split("?")[0].rstrip("/"))
    titles = ST.get("titles") or ["Program Manager"]
    found, first = {}, True
    for host in hosts[: a.max_companies]:
        if site_blocked(host):
            log(f"{host}: blocked {site_blocked(host):.0f} more min - skipped"); continue
        try:
            if known.get(host, {}).get("status") == "not_sf":
                continue
            n_host = 0
            for i, t in enumerate(titles):
                if known.get(host, {}).get("status") == "not_sf":
                    break
                for page in range(a.pages):
                    if not first:
                        pause("between_pages", log)
                    first = False
                    q = {"q": t, "locationsearch": ""}
                    if page:
                        q["startrow"] = str(page * 25)
                    code, txt = get(f"https://{host}/search/?" + urllib.parse.urlencode(q))
                    if code == 429:
                        check_block("429", host, log)
                    if host not in known:                       # first request = detection
                        ok = code == 200 and "jobTitle-link" in txt
                        known[host] = {"status": "sf" if ok else "not_sf", "checked": dt.date.today().isoformat()}
                        COMPANIES_JSON.write_text(json.dumps(known, indent=1), encoding="utf-8")
                        log(f"{host}: {known[host]['status']} (HTTP {code})")
                        if not ok:
                            break
                    if code != 200:
                        log(f"{host}: HTTP {code} for {t!r}"); break
                    if "jobTitle-link" not in txt:
                        check_block(txt[:3000], host, log)
                    rs = rows(txt)
                    for path, title, loc in rs:
                        url = f"https://{host}{path}".rstrip("/") + "/"
                        if url in found or not title_ok(title):
                            continue
                        found[url] = {"company": host, "title": title, "location": loc, "job_url": url,
                                      "checked": dt.datetime.now().isoformat(timespec="seconds")}
                        n_host += 1
                    if len(rs) < 25:
                        break
            if known.get(host, {}).get("status") == "sf":
                log(f"{host}: {n_host} matching jobs")
        except SiteBlocked:
            continue
    new = [r for u, r in found.items() if u.rstrip("/") not in applied]
    (DATA / "links_pulled.txt").write_text("".join(r["job_url"] + "\n" for r in new), encoding="utf-8")
    with open(DATA / "pulled_jobs.jsonl", "a", encoding="utf-8") as f:
        for r in found.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_sf = sum(v["status"] == "sf" for v in known.values())
    log(f"DONE: {n_sf} SuccessFactors companies, {len(new)} new matching job links")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
