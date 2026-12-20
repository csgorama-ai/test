"""Pull open jobs from Phenom career sites (careers.<company>.com/<cc>/en/...; no public job API, but every
search-results page carries the results as JSON in phApp.ddo.eagerLoadRefineSearch).
1. Companies: Phenom/config/companies.txt (one host per line, # = comment). A host is checked once for the
   Phenom page (tries /in/en, /global/en, /us/en); the result is kept in data/companies.json.
2. For each Phenom company and each search title in config/search_terms.json "titles": one search-results page
   (plain HTTP GET, human pace 6-15 s). Titles are filtered with apply_title_keywords / apply_title_exclude.
3. Output: data/links_pulled.txt (guest apply URLs of open matching jobs, already-applied removed) for the apply
   script's --links-file, and data/pulled_jobs.jsonl (title, company, location, URLs, checked time).
   Jobs whose Apply leaves Phenom (externalApply, e.g. Workday) go to data/external_apply.txt.
Usage: python3 Phenom/01_Pull_Jobs/pull_phenom_jobs.py [--max-companies 60] [--pages 1]
Human pace (AGENTS.md section 3): one request at a time; HTTP 429 or a block page stops that site (45 min pause).
"""
from __future__ import annotations

import argparse
import datetime as dt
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
LOCALES = ("in/en", "global/en", "us/en")
DDO_RE = re.compile(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", re.S)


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


def ddo(html_text: str) -> dict | None:
    m = DDO_RE.search(html_text or "")
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def detect(host: str) -> dict:
    """{'status': 'phenom', 'base': 'https://host/in/en'} or {'status': 'not_phenom'}."""
    for i, loc in enumerate(LOCALES):
        if i:
            pause("between_pages", log)
        base = f"https://{host}/{loc}"
        code, txt = get(base + "/search-results")
        if code == 429:
            check_block("429", host, log)
        check_block(txt[:3000] if code != 200 else "", host, log)
        d = ddo(txt) if code == 200 else None
        if d and "eagerLoadRefineSearch" in d:
            return {"status": "phenom", "base": base, "checked": dt.date.today().isoformat()}
    return {"status": "not_phenom", "checked": dt.date.today().isoformat()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-companies", type=int, default=60)
    ap.add_argument("--pages", type=int, default=1, help="result pages (10 jobs each) per search title")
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
                applied.add(r.get("job_seq") or r["job"])
    titles = ST.get("titles") or ["Program Manager"]
    links, external, rows, first = [], [], [], True
    for host in hosts[: a.max_companies]:
        if site_blocked(host):
            log(f"{host}: blocked {site_blocked(host):.0f} more min - skipped"); continue
        try:
            if host not in known:
                if not first:
                    pause("between_pages", log)
                first = False
                known[host] = detect(host)
                COMPANIES_JSON.write_text(json.dumps(known, indent=1), encoding="utf-8")
                log(f"{host}: {known[host]['status']} {known[host].get('base', '')}")
            if known[host]["status"] != "phenom":
                continue
            base = known[host]["base"]
            seen = 0
            for t in titles:
                for page in range(a.pages):
                    if not first:
                        pause("between_pages", log)
                    first = False
                    q = {"keywords": t}
                    if page:
                        q.update({"from": str(page * 10), "s": "1"})
                    code, txt = get(base + "/search-results?" + urllib.parse.urlencode(q))
                    if code == 429:
                        check_block("429", host, log)
                    if code != 200:
                        log(f"{host}: HTTP {code} for {t!r}"); break
                    check_block(txt[:3000] if "phApp" not in txt else "", host, log)
                    d = ddo(txt) or {}
                    jobs = ((d.get("eagerLoadRefineSearch") or {}).get("data") or {}).get("jobs") or []
                    for j in jobs:
                        seq = j.get("jobSeqNo") or ""
                        if not seq or seq in {r["job_seq"] for r in rows}:
                            continue
                        seen += 1
                        title = (j.get("title") or "").strip()
                        if not title_ok(title):
                            continue
                        slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")
                        row = {"company": host, "title": title, "location": j.get("location") or j.get("cityStateCountry") or "",
                               "job_seq": seq, "job_url": f"{base}/job/{j.get('jobId')}/{slug}",
                               "apply_url": f"{base}/apply?jobSeqNo={seq}&step=1&stepname=personalInformation",
                               "external": bool(j.get("externalApply")), "posted": (j.get("postedDate") or "")[:10],
                               "checked": dt.datetime.now().isoformat(timespec="seconds")}
                        rows.append(row)
                        if seq in applied:
                            continue
                        (external if row["external"] else links).append(row)
                    if len(jobs) < 10:
                        break
            log(f"{host}: {seen} jobs read, {sum(r['company'] == host for r in rows)} matching titles")
        except SiteBlocked:
            continue
    (DATA / "links_pulled.txt").write_text("".join(r["apply_url"] + "\n" for r in links), encoding="utf-8")
    (DATA / "external_apply.txt").write_text("".join(f"{r['job_url']}\t{r['title']}\t{r['company']}\n" for r in external),
                                            encoding="utf-8")
    with open(DATA / "pulled_jobs.jsonl", "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_ph = sum(v["status"] == "phenom" for v in known.values())
    log(f"DONE: {n_ph} Phenom companies, {len(links)} new guest-apply links, {len(external)} external-apply jobs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
