"""Is a job worth Sandeep's time? Eligibility check before finishing any "Additional Information Needed" /
"complete your application" / questionnaire request (user rule 2026-12-13).
Sandeep is based in Pune, India, with work authorisation for India only (no US / EU / UK visa). Jobs abroad were
applied to on a "1% chance"; before he (or a script) spends more time on one, the job page is read and checked:
  - location: India or the Gulf (UAE, Saudi Arabia, Qatar, Bahrain, Kuwait, Oman) = fine; fully remote and open to
    India = fine; on-site / hybrid elsewhere = not eligible unless the page offers visa sponsorship or relocation
  - conditions: citizenship, security clearance, "must be authorised to work in <country>", "no sponsorship",
    local residency / driving licence for that country = not eligible
  - relevance: senior programme / project / delivery / transformation / PMO / IT / operations leadership = relevant;
    clinical, dietary, trades, site construction, sales-only roles = not relevant
Verdicts are cached in ATS/data/eligibility.json (one page read per job, ever).
Pages are read one at a time at human speed (AGENTS.md section 3): a pause before every page load.
Usage: python3 shared/eligibility.py --url URL [--url URL ...] [--links-file F] [--title T --company C --location L]
"""
from __future__ import annotations
import argparse
import json
import re
import sys
import time
from pathlib import Path
ATS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS))
from shared.llm_answer import llm_chat  # noqa: E402
from shared.human import pause, check_block  # noqa: E402
CACHE = ATS / "data" / "eligibility.json"
OK_PLACES = re.compile(r"\bindia\b|bengaluru|bangalore|pune|mumbai|hyderabad|chennai|gurgaon|gurugram|noida|delhi|kolkata|"
                       r"ahmedabad|united arab emirates|\buae\b|dubai|abu dhabi|sharjah|saudi|riyadh|jeddah|dammam|qatar|doha|"
                       r"bahrain|manama|kuwait|oman|muscat", re.I)
# hard stops: any of these on the page = not eligible (no AI needed)
HARD = [
    ("citizenship required", re.compile(r"(u\.?s\.?|us|american|uk|british|canadian|australian|eu) citizen(ship)? (is )?(required|only)|"
                                        r"must be an? (u\.?s\.?|us|uk|canadian|australian) citizen|citizenship is required|"
                                        r"only (u\.?s\.?|us) citizens", re.I)),
    ("security clearance", re.compile(r"security clearance|secret clearance|top secret|ts/sci|\bsc clearance|\bdv clearance|"
                                      r"public trust clearance|clearance (is )?required", re.I)),
    ("no visa sponsorship", re.compile(r"(not|unable to|cannot|will not|won.t|do not|does not) (provide |offer |be able to )?"
                                       r"(visa |immigration |employment )?sponsor|without (the need for |requiring )?(current or future )?"
                                       r"(visa |employment )?sponsorship|no (visa )?sponsorship", re.I)),
    ("local work authorisation", re.compile(r"(must|need to) (be|have) (legally )?(authori[sz]ed|eligible|the right) to work in "
                                            r"(the )?(u\.?s|united states|uk|united kingdom|canada|australia|eu|europe|germany|"
                                            r"poland|netherlands|ireland|singapore)", re.I)),
]
PROMPT = (
    "You check whether a job is worth the time of Sandeep Jain: senior programme / delivery / transformation leader "
    "(25+ years, IT services, PMO, operations), based in Pune, India, with work authorisation for INDIA ONLY (no US, UK, "
    "EU, Canada or Australia visa; he would need sponsorship anywhere outside India and the Gulf). Reply JSON only: "
    "{\"verdict\": \"eligible\" | \"not_eligible\" | \"unclear\", \"relevant\": true/false, \"location\": \"...\", "
    "\"work_mode\": \"onsite\" | \"hybrid\" | \"remote\" | \"unknown\", \"remote_open_to_india\": true/false, "
    "\"restrictions\": [\"each condition found: citizenship, clearance, sponsorship, local authorisation, licence...\"], "
    "\"reason\": \"one short sentence\"}. Rules: India or Gulf location = location fine. Remote = fine only if it is "
    "worldwide / anywhere / APAC / includes India; remote limited to one foreign country is NOT fine. On-site or hybrid "
    "outside India and the Gulf = not_eligible unless the text explicitly offers visa sponsorship or relocation. "
    "Not relevant (clinical, medical, dietary, trades, site construction, facilities, pure sales, junior roles) = "
    "not_eligible. Use unclear only when the page text gives no location and no conditions at all.")
def _load() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}
def _save(c: dict):
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
def cached(url: str) -> dict | None:
    return _load().get(url) if url else None
def assess(text: str, title: str = "", company: str = "", location: str = "", url: str = "") -> dict:
    """Verdict from the job text (+ what we already know). Saved in the cache when url is given."""
    text = re.sub(r"\s+", " ", text or "")[:12000]
    hard = [name for name, rx in HARD if rx.search(text)]
    known = f"TITLE: {title}\nCOMPANY: {company}\nLOCATION (from our records): {location}\nURL: {url}\n\n"
    try:
        raw = llm_chat(PROMPT, known + "JOB PAGE TEXT:\n" + (text or "(page text not available)"), critical=True,
                       max_tokens=400, json_mode=True)
        d = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    except Exception as e:
        d = {"verdict": "unclear", "relevant": True, "reason": f"AI check failed: {str(e)[:80]}", "restrictions": []}
    if hard:                                              # rule hits always win: never spend time on these
        d["restrictions"] = list(dict.fromkeys(hard + list(d.get("restrictions") or [])))
        if not (OK_PLACES.search(location or "") or OK_PLACES.search(d.get("location") or "")):
            d["verdict"] = "not_eligible"
            d["reason"] = (d.get("reason") or "") + f" [rule: {', '.join(hard)}]"
    if d.get("relevant") is False:
        d["verdict"] = "not_eligible"
    d.update({"title": title, "company": company, "url": url, "checked": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "text_chars": len(text)})
    if url:
        c = _load(); c[url] = d; _save(c)
    return d
def page_text(pg, url: str, log=print) -> str:
    """Visible text of a job page (Playwright page), at human speed. '' when it does not load."""
    pause("between_pages", log)
    try:
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(6000)                          # ADP / Phenom render the job with JavaScript
        txt = pg.locator("body").inner_text()
        check_block(txt[:2000], re.sub(r"^https?://([^/]+).*", r"\1", url), log)
        return txt
    except Exception as e:
        log("  page did not load:", str(e)[:100])
        return ""
def check_urls(urls: list[str], meta: dict | None = None, log=print, recheck: bool = False) -> dict:
    """{url: verdict}; opens one Chrome window (DNS pin for ADP) only for urls not in the cache."""
    meta = meta or {}
    out, todo = {}, []
    for u in dict.fromkeys(urls):
        c = None if recheck else cached(u)
        if c:
            out[u] = c
        else:
            todo.append(u)
    if todo:
        from playwright.sync_api import sync_playwright
        from shared.dns_pin import ADP_HOSTS, chrome_dns_args
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=False, timeout=60000, args=chrome_dns_args(ADP_HOSTS))
            pg = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
            for u in todo:
                m = meta.get(u, {})
                log(f"  reading {u[-90:]}")
                out[u] = assess(page_text(pg, u, log), m.get("title", ""), m.get("company", ""), m.get("location", ""), u)
                log(f"    {out[u]['verdict']:13} {out[u].get('reason', '')[:120]}")
            b.close()
    return out
def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
def _records() -> list[dict]:
    """Every job we applied to or pulled, from all ATS folders: url, title, company, location."""
    out = []
    for f in list(ATS.glob("*/data/apply_results.jsonl")) + list(ATS.glob("*/data/pulled_jobs.jsonl")):
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for l in lines:
            try:
                r = json.loads(l)
            except Exception:
                continue
            url = r.get("job_url") or r.get("url") or r.get("job") or ""
            if not url.startswith("http") or "/apply?" in url:   # Phenom apply URL: the pulled record has the job page
                continue
            loc = r.get("location") or ", ".join(x for x in (r.get("city"), r.get("country")) if x)
            out.append({"url": url, "title": r.get("title") or "", "company": r.get("company") or r.get("site") or "",
                        "location": loc or ""})
    return out
def find_job(sender: str, subject: str, body: str, company: str = "") -> dict | None:
    """The job a reply is about, from our own records (no network): company from the sender / name, then the best
    title match in subject + body."""
    addr = (re.search(r"[\w.+-]+@([\w.-]+)", sender or "") or [None, ""])[1].lower()
    local = (re.search(r"([\w.+-]+)@", sender or "") or [None, ""])[1].lower()
    keys = set()
    if addr.endswith("breezy-mail.com"):
        keys.add(addr.split(".")[0])
    elif addr.endswith("myworkday.com"):
        keys.add(local)
    elif addr:
        parts = addr.split(".")
        keys.add(parts[-2] if len(parts) >= 2 else parts[0])
    if company:
        w = _norm(company).split()
        if w and len(w[0]) >= 4:
            keys.add(w[0])
        keys.add("-".join(w[:3]))
    keys = {k for k in keys if k and k not in ("gmail", "mail", "email", "noreply", "careers", "jobs", "talent500")}
    if not keys:
        return None
    text = " " + _norm(subject + " " + body[:4000]) + " "
    best, score, urls = None, 0, set()
    for r in _records():
        hay = (r["company"] + " " + r["url"]).lower().replace("-", " ")
        if not any(k.replace("-", " ") in hay for k in keys):
            continue
        urls.add(r["url"])
        t = _norm(r["title"])
        s = 1
        if t and f" {t} " in text:
            s = 100 + len(t)
        elif t:
            words = [w for w in t.split() if len(w) > 3]
            s = 1 + sum(w in text for w in words) * 5
        if s > score or (s == score and best and not best["location"] and r["location"]):
            best, score = r, s
    if best and not best["location"]:                     # location from the pulled record of the same job
        best = dict(best)
        best["location"] = next((r["location"] for r in _records() if r["url"] == best["url"] and r["location"]), "")
    return best if (score > 1 or len(urls) == 1) else None   # no title in the mail: only when the company has ONE job
def http_text(url: str, log=print) -> str:
    """Job page text with ONE plain HTTP request (Breezy / Phenom / Teamtailor pages are server-rendered, with the
    JobPosting data in the HTML). Human pause first. '' on failure or block."""
    import html as _h
    import urllib.request
    pause("between_pages", log)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                                                                 "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(600000).decode("utf-8", "ignore")
    except Exception as e:
        log("  page did not load:", str(e)[:100])
        return ""
    ld = " ".join(re.findall(r'<script[^>]+ld\+json[^>]*>(.*?)</script>', raw, re.S))[:4000]
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S)
    txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", raw)))
    check_block(txt[:2000], re.sub(r"^https?://([^/]+).*", r"\1", url), log)
    return (txt + " JOBPOSTING DATA: " + ld) if ld else txt
def check_mail(sender: str, subject: str, body: str, company: str = "", log=print) -> dict:
    """Verdict for a 'complete your application' / questionnaire mail: our job record -> its page (one HTTP read,
    cached) -> assess. Without a job record, the mail text alone is assessed."""
    job = find_job(sender, subject, body, company)
    if job:
        c = cached(job["url"])
        if c:
            return c
        txt = http_text(job["url"], log)
        return assess(f"{txt}\n\nEMAIL FROM THE COMPANY:\n{body[:3000]}", job["title"], company or job["company"],
                      job["location"], job["url"])
    d = assess(f"EMAIL FROM THE COMPANY (no job page found):\n{subject}\n{body[:5000]}", "", company, "")
    d["url"] = ""
    return d
def line(d: dict) -> str:
    r = ", ".join(d.get("restrictions") or [])
    return (f"{(d.get('company') or '')[:35]} - {(d.get('title') or '')[:60]} ({d.get('location') or '?'}, "
            f"{d.get('work_mode') or '?'}): {d.get('reason', '')[:140]}{' [' + r[:80] + ']' if r else ''}")
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--links-file")
    ap.add_argument("--title", default="")
    ap.add_argument("--company", default="")
    ap.add_argument("--location", default="")
    ap.add_argument("--recheck", action="store_true", help="read the page again even if cached")
    a = ap.parse_args()
    urls = list(a.url)
    if a.links_file:
        urls += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    meta = {u: {"title": a.title, "company": a.company, "location": a.location} for u in urls}
    res = check_urls(urls, meta, recheck=a.recheck)
    for u, d in res.items():
        print(f"{d['verdict']:13} {line(d)}\n              {u}")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
