"""Pull open jobs for the guest-form ATS projects that have no public job API: Teamtailor, Zoho Recruit, Manatal.
1. Companies: <company>.<ats host> names from the Internet Archive CDX index (when reachable) plus links found
   earlier (ATS/Survey/*<ats>*.txt); cumulative in <Project>/data/companies.txt.
2. Each company's own job board page is read once per run (plain HTTP GET, human pace 6-15 s); job links whose
   title matches config/search_terms.json are kept, closed ones drop out.
3. Output: <ATS>/<Project>/data/links_pulled.txt (open matching jobs, already-applied removed) for the apply
   script's --links-file, and pulled_jobs.jsonl (title, URL, checked time).
Usage: python3 shared/pull_guest_jobs.py teamtailor|zoho|manatal [--max-companies 150]
Human pace (AGENTS.md section 3): one request at a time; HTTP 429 or a block page stops the run (45 min pause).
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

ATS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS))
from shared.human import pause, check_block, site_blocked, SiteBlocked  # noqa: E402
from shared.guest_answers import title_ok  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
SITES = {
    "teamtailor": {"dir": "Teamtailor", "site": "teamtailor.com", "cdx": "*.teamtailor.com",
                   "host": re.compile(r"\b([a-z0-9-]+)\.teamtailor\.com", re.I), "skip": {"www", "app", "career", "api", "status", "support", "assets"},
                   "board": "https://{c}.teamtailor.com/jobs",
                   "job": re.compile(r'href="(https://{c}\.teamtailor\.com/jobs/\d+-[a-z0-9-]+)"', re.I)},
    "zoho": {"dir": "ZohoRecruit", "site": "zohorecruit.com", "cdx": "*.zohorecruit.com",
             "host": re.compile(r"\b([a-z0-9-]+)\.zohorecruit\.com", re.I), "skip": {"www", "recruit", "accounts", "help"},
             "board": "https://{c}.zohorecruit.com/jobs/Careers",
             "job": re.compile(r'href="(https://{c}\.zohorecruit\.com/jobs/Careers/\d+/[^"?#]+)', re.I)},
    "manatal": {"dir": "Manatal", "site": "careers-page.com", "cdx": "*.careers-page.com",
                "host": re.compile(r"\b([a-z0-9-]+)\.careers-page\.com", re.I), "skip": {"www", "app"},
                "board": "https://{c}.careers-page.com/",
                "job": re.compile(r'href="((?:https://{c}\.careers-page\.com)?/jobs/[0-9a-f-]{{20,}})/?"[^>]*>\s*(?:<[^>]+>\s*)*([^<]{{3,140}})', re.I)},
    # path-based boards with public JSON job lists (no HTML parsing)
    "greenhouse": {"dir": "Greenhouse", "site": "greenhouse.io", "cdx": "job-boards.greenhouse.io/*",
                   "host": re.compile(r"(?:job-boards|boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([a-z0-9_-]+)", re.I),
                   "skip": {"embed", "jobs", "api", "v1"},
                   "api": "https://boards-api.greenhouse.io/v1/boards/{c}/jobs",
                   "api_jobs": lambda d: [(j.get("absolute_url", ""), j.get("title", "")) for j in d.get("jobs", [])]},
    "lever": {"dir": "Lever", "site": "lever.co", "cdx": "jobs.lever.co/*",
              "host": re.compile(r"jobs\.lever\.co/([a-z0-9_.-]+)", re.I), "skip": {"embed", "api"},
              "api": "https://api.lever.co/v0/postings/{c}?mode=json",
              "api_jobs": lambda d: [(j.get("hostedUrl", ""), j.get("text", "")) for j in (d if isinstance(d, list) else [])]},
}
CLOSED_RE = re.compile(r"no longer (open|available|accepting)|position (has been )?(filled|closed)|job (is )?closed|"
                       r"page (was )?not found|this job (has )?expired|no longer active", re.I)


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S ") + " ".join(str(x) for x in a), flush=True)


def get(url: str, timeout: int = 60) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(400000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def slug_title(url: str) -> str:
    last = url.rstrip("/").rsplit("/", 1)[-1]
    last = re.sub(r"^\d+-", "", urllib.parse.unquote(last))
    return re.sub(r"[-_+]+", " ", last).strip()


def cdx_candidates(pattern: str, job_re, since_year: int, max_pages: int) -> list[str]:
    found, resume = [], ""
    for p in range(max_pages):
        url = (f"https://web.archive.org/cdx/search/cdx?url={urllib.parse.quote(pattern, safe='*/:')}&fl=original"
               f"&collapse=urlkey&filter=statuscode:200&from={since_year}&limit=5000&showResumeKey=true")
        if resume:
            url += "&resumeKey=" + urllib.parse.quote(resume)
        code, txt = 0, ""
        for attempt in range(3):
            try:
                code, txt = get(url, 180)
                if code == 200:
                    break
            except Exception as e:
                log(f"  CDX retry {attempt + 1}: {type(e).__name__}")
            pause("between_pages")
        if code != 200:
            break
        lines = txt.strip().splitlines()
        resume = lines[-1].strip() if len(lines) >= 2 and lines[-2].strip() == "" else ""
        for l in lines:
            u = l.strip().split("?")[0]
            if job_re.match(u):
                found.append(u.replace("http://", "https://").rstrip("/"))
        log(f"  archive page {p + 1}: {len(set(found))} job URLs so far")
        if not resume:
            break
        pause("between_pages")
    return list(dict.fromkeys(found))


def applied(results: Path) -> set[str]:
    done = set()
    if results.exists():
        for l in results.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") in ("applied", "needs_review", "captcha") or (r.get("status") == "failed" and r.get("live")):
                done.add((r.get("job") or "").split("?")[0].rstrip("/"))
    return done


def archive_companies(cfg, since_year: int, max_pages: int) -> set[str]:
    out, resume = set(), ""
    for p in range(max_pages):
        url = (f"https://web.archive.org/cdx/search/cdx?url={cfg['cdx']}&fl=original&collapse=urlkey"
               f"&from={since_year}&limit=5000&showResumeKey=true")
        if resume:
            url += "&resumeKey=" + urllib.parse.quote(resume)
        try:
            code, txt = get(url, 180)
        except Exception as e:
            log(f"  archive not reachable ({type(e).__name__}) - using the companies already known"); break
        if code != 200 or "Temporarily Offline" in txt[:400]:
            log(f"  archive answered {code} / offline - using the companies already known"); break
        lines = txt.strip().splitlines()
        resume = lines[-1].strip() if len(lines) >= 2 and lines[-2].strip() == "" else ""
        out |= {m.lower() for m in cfg["host"].findall(txt)} - cfg["skip"]
        log(f"  archive page {p + 1}: {len(out)} companies")
        if not resume:
            break
        pause("between_pages")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ats", choices=sorted(SITES))
    ap.add_argument("--since-year", type=int, default=dt.date.today().year)
    ap.add_argument("--max-pages", type=int, default=20, help="archive index pages (5000 URLs each)")
    ap.add_argument("--max-companies", type=int, default=150, help="company job pages read per run (human pace)")
    a = ap.parse_args()
    cfg = SITES[a.ats]
    data = ATS / cfg["dir"] / "data"
    data.mkdir(parents=True, exist_ok=True)
    comp_f, read_f = data / "companies.txt", data / "companies_read.json"
    pulled, links = data / "pulled_jobs.jsonl", data / "links_pulled.txt"
    if site_blocked(cfg["site"]):
        log(f"{cfg['site']} is paused (block cool-down) - skipped"); return 3
    companies = set(comp_f.read_text(encoding="utf-8").split()) if comp_f.exists() else set()
    for f in (ATS / "Survey").glob(f"*{a.ats}*.txt"):           # seed: links found earlier
        companies |= {m.lower() for m in cfg["host"].findall(f.read_text(encoding="utf-8", errors="ignore"))}
    companies |= archive_companies(cfg, a.since_year, a.max_pages)
    companies -= cfg["skip"]
    comp_f.write_text("\n".join(sorted(companies)) + "\n", encoding="utf-8")
    read = json.loads(read_f.read_text(encoding="utf-8")) if read_f.exists() else {}
    order = sorted(companies, key=lambda c: (read.get(c, ""), c))[: a.max_companies]
    log(f"{a.ats}: {len(companies)} companies known; reading {len(order)} job pages one at a time")
    jobs = {}
    if pulled.exists():
        for l in pulled.read_text(encoding="utf-8").splitlines():
            try:
                j = json.loads(l); jobs[j["url"]] = j
            except Exception:
                pass
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    for i, c in enumerate(order, 1):
        try:
            code, body = get((cfg.get("api") or cfg["board"]).format(c=c), 40)
        except Exception:
            code, body = 0, ""
        if code == 429:
            log("  rate-limited (HTTP 429): stopping now, 45 min pause")
            try:
                check_block("429 too many requests", cfg["site"], log)
            except SiteBlocked:
                pass
            break
        try:
            check_block(body[:2000], cfg["site"], log)
        except SiteBlocked:
            break
        if code in (200, 404):
            for u in [u for u, j in jobs.items() if j.get("company") == c]:
                del jobs[u]                                  # closed jobs drop out
            if cfg.get("api"):
                try:
                    pairs = cfg["api_jobs"](json.loads(body)) if code == 200 else []
                except Exception:
                    pairs = []
                for u, t in pairs:
                    if u and title_ok(t):
                        jobs[u.rstrip("/")] = {"url": u.rstrip("/"), "company": c, "title": t[:160], "pulled": stamp}
            else:
                rx = re.compile(cfg["job"].pattern.replace("{c}", re.escape(c)), re.I)
                for m in rx.finditer(body):
                    u = m.group(1)
                    if u.startswith("/"):
                        u = f"https://{c}.{cfg['site']}" + u
                    t = html.unescape(m.group(2)).strip() if m.lastindex and m.lastindex >= 2 else slug_title(u)
                    if title_ok(t):
                        jobs[u.rstrip("/")] = {"url": u.rstrip("/"), "company": c, "title": t[:160], "pulled": stamp}
            read[c] = stamp
        if i % 25 == 0 or i == len(order):
            read_f.write_text(json.dumps(read), encoding="utf-8")
            log(f"  {i}/{len(order)} companies read, {len(jobs)} matching jobs")
        if i < len(order):
            pause("between_pages")
    read_f.write_text(json.dumps(read), encoding="utf-8")
    with open(pulled, "w", encoding="utf-8") as f:
        for j in jobs.values():
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    done = applied(data / "apply_results.jsonl")
    out = [u for u in jobs if u not in done]
    links.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
    log(f"DONE {a.ats}: {len(out)} open matching job links -> {links}")
    return 0


def G_title_ok(t: str) -> bool:
    return title_ok(t)


if __name__ == "__main__":
    raise SystemExit(main())
