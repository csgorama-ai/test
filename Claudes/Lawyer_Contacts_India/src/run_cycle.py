"""One cycle: find lawyers' OWN websites (search: DuckDuckGo HTML, Bing as fallback - never Google), read up to 4
pages per site (home, contact, about, team), save emails / Indian phone numbers. Stops after `per_cycle` new lawyers.
* City x specialty combinations are worked through in order; the position is kept in data/state.json.
* Directories / aggregators (config skip_domains) are never opened. robots.txt is respected.
* Human pace (config pace_seconds); one request at a time; HTTP 429 / captcha / block page -> search engine or
  site left for this cycle. Plain HTTP only (no browser), so other projects are not affected.
* Dedupe: one row per website domain; specialties and cities are merged; emails / phones merged.
Output: data/lawyers.db (table lawyers) and data/lawyers.csv (rewritten each cycle).
Search engine: Brave web search (DuckDuckGo / Bing tested 2026-12-11: blocked / degraded).
Usage: python3 src/run_cycle.py [--per-cycle 50] [--dry-run]
"""
from __future__ import annotations
import argparse
import csv
import datetime as dt
import json
import random
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import extract as X  # noqa: E402

CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)
STATE = DATA / "state.json"
DB = DATA / "lawyers.db"
LOG = LOGS / f"cycle_{dt.datetime.now():%Y%m%d_%H%M%S}.log"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
BLOCK_RE = re.compile(r"unusual traffic|are you a robot|captcha|verify you are human|access denied|too many requests|"
                      r"anomaly|challenge-form", re.I)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def wait(kind: str):
    lo, hi = CFG["pace_seconds"][kind]
    time.sleep(random.uniform(lo, hi))


def get(url: str, timeout: int = 25) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
                                               "Accept": "text/html,application/xhtml+xml"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = r.headers.get("Content-Type", "")
            if "html" not in ctype and "text" not in ctype:
                return r.status, "", r.url
            return r.status, r.read(600000).decode("utf-8", "replace"), r.url
    except urllib.error.HTTPError as e:
        return e.code, "", url
    except Exception:
        return 0, "", url


# ---------------------------------------------------------------- search (no Google)
def ddg(q: str) -> list[str] | None:
    code, body, _ = get("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q, "kl": "in-en"}))
    if code != 200 or BLOCK_RE.search(body[:5000]) and "result__a" not in body:
        log(f"  DuckDuckGo: HTTP {code} / block page")
        return None
    out = []
    for h in re.findall(r'class="result__a"[^>]*href="([^"]+)"', body):
        if "uddg=" in h:
            h = urllib.parse.unquote(re.search(r"uddg=([^&]+)", h).group(1))
        out.append(h)
    return out


def bing(q: str) -> list[str] | None:
    code, body, _ = get("https://www.bing.com/search?" + urllib.parse.urlencode({"q": q, "cc": "IN", "mkt": "en-IN"}))
    if code != 200 or (BLOCK_RE.search(body[:8000]) and "b_algo" not in body):
        log(f"  Bing: HTTP {code} / block page")
        return None
    import base64, html as _h
    out = []
    for h in re.findall(r'<li class="b_algo".*?<a[^>]+href="(https?://[^"]+)"', body, re.S):
        h = _h.unescape(h)
        m = re.search(r"[?&]u=a1([^&]+)", h)          # bing.com/ck/a?...&u=a1<base64url of the real link>
        if m:
            try:
                b = m.group(1); h = base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "ignore")
            except Exception:
                continue
        if not domain(h).endswith("bing.com"):
            out.append(h)
    return out


def brave(q: str) -> list[str] | None:
    """Brave web search page (independent index, not Google). Results sit in the page as url / href values."""
    import html as _h
    code, body, _ = get("https://search.brave.com/search?" + urllib.parse.urlencode({"q": q, "source": "web"}))
    if code != 200 or body.count('data-type="web"') == 0:
        log(f"  Brave: HTTP {code} / no results block")
        return None
    out = []
    for u in re.findall(r'(?:href|url)\s*[=:]\s*"(https?://[^"]+)"', body):
        u = _h.unescape(u)
        if re.search(r"brave\.(com|app)|bravesoftware|hackerone|imgs\.search|cdn\.search|g\.page", u):
            continue
        if u not in out:
            out.append(u)
    return out


KEY_FILE = ROOT / "config" / "brave_api_key.txt"


def brave_api(q: str) -> list[str] | None:
    """Official Brave Search API (free plan: 2000 searches / month, 1 per second). Key in config/brave_api_key.txt."""
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    req = urllib.request.Request(CFG["brave_endpoint"] + "?" + urllib.parse.urlencode({"q": q, "country": "IN", "count": 20}),
                                 headers={"Accept": "application/json", "X-Subscription-Token": key})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read())
    except Exception as e:
        log(f"  Brave API: {str(e)[:80]}")
        return None
    return [x.get("url", "") for x in (d.get("web") or {}).get("results", [])]


ENGINES = {"brave_api": brave_api, "brave": brave, "bing": bing, "ddg": ddg}


def domain(u: str) -> str:
    d = urllib.parse.urlparse(u).netloc.lower().split(":")[0]
    return d[4:] if d.startswith("www.") else d


def skip(u: str) -> bool:
    d = domain(u)
    return not d or any(d == s or d.endswith("." + s) for s in CFG["skip_domains"])


# ---------------------------------------------------------------- storage
def db():
    con = sqlite3.connect(str(DB))
    con.execute("""CREATE TABLE IF NOT EXISTS lawyers (domain TEXT PRIMARY KEY, name TEXT, website TEXT,
        emails TEXT, phones TEXT, cities TEXT, specialties TEXT, source_pages TEXT, first_seen TEXT, updated TEXT)""")
    con.execute("CREATE TABLE IF NOT EXISTS visited (domain TEXT PRIMARY KEY, at TEXT, result TEXT)")
    return con


def merge(old: str, new: list[str]) -> str:
    items = [x for x in (old or "").split("; ") if x]
    for n in new:
        if n and n not in items:
            items.append(n)
    return "; ".join(items)


def save(con, d, name, site, em, ph, city, spec, pages) -> bool:
    """True when this is a NEW lawyer. Same email / phone on another domain = the same lawyer (dedupe)."""
    now = dt.datetime.now().isoformat(timespec="seconds")
    row = con.execute("SELECT * FROM lawyers WHERE domain=?", (d,)).fetchone()
    if not row:
        for e in em + ph:
            row = con.execute("SELECT * FROM lawyers WHERE emails LIKE ? OR phones LIKE ?", (f"%{e}%", f"%{e}%")).fetchone()
            if row:
                break
    if row:
        con.execute("UPDATE lawyers SET emails=?, phones=?, cities=?, specialties=?, source_pages=?, updated=? WHERE domain=?",
                    (merge(row[3], em), merge(row[4], ph), merge(row[5], [city]), merge(row[6], [spec]),
                     merge(row[7], pages), now, row[0]))
        con.commit()
        return False
    con.execute("INSERT INTO lawyers VALUES (?,?,?,?,?,?,?,?,?,?)",
                (d, name, site, "; ".join(em), "; ".join(ph), city, spec, "; ".join(pages), now, now))
    con.commit()
    return True


def export(con):
    rows = con.execute("SELECT name, website, emails, phones, cities, specialties, source_pages, first_seen FROM lawyers "
                       "ORDER BY first_seen").fetchall()
    with open(DATA / "lawyers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "website", "emails", "phones", "cities", "specialties", "source_pages", "first_seen"])
        w.writerows(rows)
    return len(rows)


# ---------------------------------------------------------------- one site
def robots_ok(site: str) -> bool:
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(urllib.parse.urljoin(site, "/robots.txt"))
    try:
        code, body, _ = get(urllib.parse.urljoin(site, "/robots.txt"), 15)
        if code != 200:
            return True
        rp.parse(body.splitlines())
        return rp.can_fetch(UA, site)
    except Exception:
        return True


def read_site(url: str) -> dict | None:
    p = urllib.parse.urlparse(url)
    site = f"{p.scheme}://{p.netloc}/"
    if not robots_ok(site):
        return {"result": "robots.txt disallows"}
    wait("between_pages")
    code, home, final = get(site)
    if code in (403, 429) or BLOCK_RE.search(home[:3000]):
        return {"result": f"blocked ({code})"}
    if code != 200 or not home:
        return {"result": f"HTTP {code}"}
    if not X.looks_like_lawyer(home):
        return {"result": "not a lawyer site"}
    em, ph, pages = X.emails(home), X.phones(home), [final]
    for link in X.contact_links(home, final)[: CFG["max_pages_per_site"] - 1]:
        if em and ph and len(pages) >= 2:
            break
        wait("between_pages")
        c2, b2, f2 = get(link)
        if c2 == 200 and b2:
            pages.append(f2)
            em += [e for e in X.emails(b2) if e not in em]
            ph += [x for x in X.phones(b2) if x not in ph]
    if not em and not ph:
        return {"result": "no contact details"}
    return {"result": "ok", "name": X.title_name(home), "site": site, "emails": em[:5], "phones": ph[:5], "pages": pages}


# ---------------------------------------------------------------- cycle
def queries():
    for city in CFG["cities"]:
        for spec in CFG["specialties"]:
            short = spec.replace(" lawyer", "").replace(" advocate", "")
            for t in CFG["query_templates"]:
                yield city, spec, t.format(city=city, specialty=spec, specialty_short=short)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-cycle", type=int, default=CFG["per_cycle"])
    ap.add_argument("--max-searches", type=int, default=CFG["max_searches_per_cycle"])
    ap.add_argument("--dry-run", action="store_true", help="search + read, print only, nothing saved")
    ap.add_argument("--seed-file", help="read these websites (one per line: url<TAB>city<TAB>specialty) instead of searching")
    a = ap.parse_args()
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"next": 0}
    allq = list(queries())
    con = db()
    visited = {r[0] for r in con.execute("SELECT domain FROM visited")}
    new = searches = 0
    engines = (["brave_api"] if KEY_FILE.exists() else ["brave"])   # API when a key exists; 2026-12-11: DuckDuckGo = bot check (202), Bing = same unrelated results for every query
    i = st.get("next", 0)
    log(f"cycle: target {a.per_cycle} new lawyers, max {a.max_searches} searches, starting at query {i}/{len(allq)}")
    if a.seed_file:
        seeds = [l.split("\t") for l in Path(a.seed_file).read_text(encoding="utf-8").splitlines() if l.strip()]
        allq, engines = [], []
        for parts in seeds:
            u, city, spec = (parts + ["", "", ""])[:3]
            d = domain(u)
            if new >= a.per_cycle or skip(u) or d in visited:
                continue
            wait("between_sites")
            r = read_site(u)
            visited.add(d)
            con.execute("INSERT OR REPLACE INTO visited VALUES (?,?,?)", (d, dt.datetime.now().isoformat(timespec="seconds"), r["result"]))
            con.commit()
            if r["result"] != "ok":
                log(f"    - {d}: {r['result']}"); continue
            is_new = save(con, d, r["name"], r["site"], r["emails"], r["phones"], city, spec, r["pages"])
            new += int(is_new)
            log(f"    {'NEW' if is_new else 'dup'} {d}: {r['emails'][:2]} {r['phones'][:2]} | {r['name'][:50]}")
    while new < a.per_cycle and searches < a.max_searches and engines:
        city, spec, q = allq[i % len(allq)]
        i += 1
        if searches:
            wait("between_searches")
        res = None
        while engines and res is None:
            res = ENGINES[engines[0]](q)
            if res is None:
                log(f"  {engines[0]} unavailable - dropped for this cycle")
                engines.pop(0)
        searches += 1
        if res is None:
            break
        cands = []
        for u in res[: CFG["search_results_per_query"]]:
            d = domain(u)
            if skip(u) or d in visited or d in [domain(c) for c in cands]:
                continue
            cands.append(u)
        log(f"[{searches}] {q!r}: {len(res)} results, {len(cands)} new websites")
        for u in cands:
            if new >= a.per_cycle:
                break
            d = domain(u)
            wait("between_sites")
            r = read_site(u)
            visited.add(d)
            if not a.dry_run:
                con.execute("INSERT OR REPLACE INTO visited VALUES (?,?,?)",
                            (d, dt.datetime.now().isoformat(timespec="seconds"), r["result"]))
                con.commit()
            if r["result"] != "ok":
                log(f"    - {d}: {r['result']}")
                continue
            is_new = a.dry_run or save(con, d, r["name"], r["site"], r["emails"], r["phones"], city, spec, r["pages"])
            new += int(is_new)
            log(f"    {'NEW' if is_new else 'dup'} {d}: {r['emails'][:2]} {r['phones'][:2]} | {r['name'][:50]}")
    if not a.dry_run and allq:
        st["next"] = i % len(allq)
        st["last_cycle"] = dt.datetime.now().isoformat(timespec="seconds")
        STATE.write_text(json.dumps(st), encoding="utf-8")
    total = export(con)
    log(f"DONE: {new} new lawyer(s) this cycle, {searches} searches, {total} lawyers in data/lawyers.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
