"""Script 2: import Workday sites/jobs from saved Google result pages (Workday-Search*.html).

Each file is imported once, then moved to archive\\Workday_Search_HTML\\.
--expand then asks every newly found Workday site for its OPEN jobs via Workday's public search API
(titles from config\\search_terms.json, filtered to the configured location terms).

  python 02_Import_Workday_Sites_From_Google_HTML\\import_workday_sites.py [--expand] [--expand-all] [--dry-run]
  python ...\\import_workday_sites.py --urls "https://x.wd5.myworkdayjobs.com/en-US/site/job/..."   (no HTML needed)
"""
import argparse
import json
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # ATS root (shared/, config/, data/)
from shared import common as C  # noqa: E402
from shared.human import pause  # noqa: E402  human-speed rule (AGENTS.md section 3)

# Workday's CDN returns HTTP 429 for bare/odd User-Agents; a normal browser UA is accepted.
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0.0.0 Safari/537.36",
      "Content-Type": "application/json", "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9"}


def upsert(con, rec: dict, source: str) -> tuple[bool, bool]:
    """Returns (new_site, new_job)."""
    existing = con.execute("SELECT api_url FROM workday_sites WHERE lower(api_url)=lower(?)", (rec["api_url"],)).fetchone()
    if existing:                         # same site spelled with different case (JCI vs jci): keep the first spelling
        rec = {**rec, "api_url": existing[0]}
    cur = con.execute("INSERT OR IGNORE INTO workday_sites (api_url, base_url, host, tenant, site, first_seen) "
                      "VALUES (?,?,?,?,?,?)",
                      (rec["api_url"], rec["base_url"], rec["host"], rec["tenant"], rec["site"], C.now()))
    new_site = cur.rowcount > 0
    new_job = False
    if rec.get("job_url"):
        cur = con.execute("INSERT OR IGNORE INTO workday_jobs (job_url, api_url, title, source, status_at) "
                          "VALUES (?,?,?,?,?)", (rec["job_url"], rec["api_url"], rec["title"], source, C.now()))
        new_job = cur.rowcount > 0
    return new_site, new_job


def api_search(api_url: str, text: str, limit: int) -> list[dict]:
    body = json.dumps({"appliedFacets": {}, "limit": limit, "offset": 0, "searchText": text}).encode()
    for wait in (0, 60, 180):             # back off politely on HTTP 429 (human pace), then give up on the site
        time.sleep(wait)
        req = urllib.request.Request(api_url, data=body, headers=UA, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=int(C.load_json("settings.json").get("api_timeout_seconds", 30))) as r:
                return json.loads(r.read()).get("jobPostings", [])
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            print(f"   429 rate limited, waiting {wait or 15}s...")
    raise RuntimeError("still rate limited (HTTP 429)")


def expand_site(con, site, terms: dict, settings: dict) -> int:
    added, failed = 0, False
    loc_terms = [t.lower() for t in terms["expand_location_terms"]]
    for title in terms["titles"]:
        try:
            postings = api_search(site["api_url"], title, settings["expand_page_size"])
        except Exception as e:
            print(f"   ! {site['host']}/{site['site']}: {type(e).__name__} {e}")
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                # breadcrumb gave a location (e.g. Mumbai-India) instead of a site name: not a real career site
                con.execute("UPDATE workday_sites SET apply_mode='invalid', expanded_at=?, notes=? WHERE api_url=?",
                            (C.now(), "API 404: not a Workday career site name", site["api_url"]))
                con.commit()
                return 0
            con.execute("UPDATE workday_sites SET notes=? WHERE api_url=?", (f"expand failed: {e}"[:200], site["api_url"]))
            failed = True
            break
        for p in postings:
            loc = p.get("locationsText", "")
            if loc_terms and not any(t in loc.lower() for t in loc_terms):
                continue
            url = site["base_url"] + p["externalPath"].split("/apply")[0]
            cur = con.execute("INSERT OR IGNORE INTO workday_jobs (job_url, api_url, title, location, source, status_at) "
                              "VALUES (?,?,?,?,?,?)", (url, site["api_url"], p.get("title", ""), loc, "api", C.now()))
            added += cur.rowcount
        pause("between_pages")             # human speed between API reads (settings.json human_pace)
    if not failed:                      # only mark done when the whole listing succeeded
        con.execute("UPDATE workday_sites SET expanded_at=? WHERE api_url=?", (C.now(), site["api_url"]))
    con.commit()
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expand", action="store_true", help="list open jobs for sites not yet expanded")
    ap.add_argument("--expand-all", action="store_true", help="re-list open jobs for every known site")
    ap.add_argument("--urls", nargs="*", help="import these URLs directly")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    con = C.db()
    terms, settings = C.load_json("search_terms.json"), C.load_json("settings.json")
    arch = C.ARCHIVE / "Workday_Search_HTML"
    arch.mkdir(parents=True, exist_ok=True)

    sources = [(f.name, f.read_text(encoding="utf8", errors="ignore"), f) for f in C.saved_pages()]
    if a.urls:
        sources.append(("cli-urls", "\n".join(a.urls), None))
    if not sources:
        print(f"No {C.HTML_GLOB} files in {C.ROOT} or {C.DOWNLOAD_DIR} (and no --urls).")
    for name, text, path in sources:
        if path and con.execute("SELECT 1 FROM processed_html_files WHERE name=?", (name,)).fetchone():
            print(f"skip (already imported): {name}")
            continue
        recs = C.parse_workday_urls(text)
        sites = {r["api_url"] for r in recs}
        new_s = new_j = 0
        for r in recs:
            if a.dry_run:
                print("  ", r["host"], r["site"], r["title"] or "(site only)")
                continue
            s, j = upsert(con, r, name)
            new_s += s
            new_j += j
        con.commit()
        print(f"{name}: {len(recs)} urls, {len(sites)} sites ({new_s} new), {new_j} new jobs")
        if path and not recs:
            print("   ! no Workday links found - left in place (not marked processed) so you can check it")
            continue
        if path and not a.dry_run:
            con.execute("INSERT INTO processed_html_files VALUES (?,?,?)", (name, C.now(), len(recs)))
            con.commit()
            shutil.move(str(path), str(arch / name))

    if (a.expand or a.expand_all) and not a.dry_run:
        q = ("SELECT * FROM workday_sites WHERE apply_mode NOT IN ('captcha','invalid')"
             + ("" if a.expand_all else " AND expanded_at IS NULL")
             # never-refreshed first, then the one refreshed longest ago: a run cut short by a time limit
             # is continued by the next run instead of re-checking the same companies
             + " ORDER BY expanded_at IS NOT NULL, expanded_at ASC")
        for site in con.execute(q).fetchall():
            n = expand_site(con, site, terms, settings)
            print(f" expanded {site['host']}/{site['site']}: +{n} jobs")

    r = con.execute("SELECT (SELECT COUNT(*) FROM workday_sites), (SELECT COUNT(*) FROM workday_jobs), "
                    "(SELECT COUNT(*) FROM workday_jobs WHERE status='pending')").fetchone()
    print(f"DB: {r[0]} sites, {r[1]} jobs ({r[2]} pending)")


if __name__ == "__main__":
    main()
