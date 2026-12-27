"""Shared multi-worker scrape engine: web search → website email crawl.

Search rotates Seznam / Brave / Mojeek (Jobs/multi_search.py); Google, Bing and
DuckDuckGo are not used.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from . import db as dbmod
from . import company_phones_db as phones_db
from .email_crawl import crawl_site_for_emails, extract_company_links
from .phone_crawl import crawl_site_for_phones

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR.parent))
_JOBS_DIR = _SHARED_DIR.parents[2] / "Jobs"
if str(_JOBS_DIR) not in sys.path:
    sys.path.insert(0, str(_JOBS_DIR))

import multi_search  # noqa: E402
from multi_search import SearchBlocked  # noqa: E402

_NTFY_DIR = _SHARED_DIR.parents[2] / "ntfy"
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False


class NtfyProgress:
    """Phone updates at start/finish and every N new companies or emails this run."""

    def __init__(
        self,
        label: str,
        db_path: Path,
        *,
        every: int = 1000,
        print_lock: threading.Lock | None = None,
    ):
        self.label = label
        self.db_path = Path(db_path)
        self.every = max(0, int(every or 0))
        self.print_lock = print_lock or threading.Lock()
        self._lock = threading.Lock()
        self.started = time.time()
        conn = dbmod.connect(self.db_path)
        stats = dbmod.status_counts(conn)
        conn.close()
        self.base_companies = int(stats["companies"])
        self.base_emails = int(stats["emails"])
        self._next_co = self.every
        self._next_em = self.every

    def _log(self, msg: str) -> None:
        with self.print_lock:
            print(f"[{_ts()}] [ntfy] {msg}", flush=True)

    def started_notice(self, extra: str = "") -> None:
        if os.environ.get("NTFY_OUTER_WRAP"):
            return
        body = (
            f"DB companies={self.base_companies} emails={self.base_emails}\n"
            f"ntfy every {self.every or 'off'} new companies / emails"
        )
        if extra:
            body = f"{extra}\n{body}"
        ntfy_notify(f"Started: {self.label}", body, tags="hourglass_flowing_sand")
        self._log(f"started — every {self.every or 'off'}")

    def check(self) -> None:
        if not self.every or os.environ.get("NTFY_OUTER_WRAP"):
            return
        conn = dbmod.connect(self.db_path)
        stats = dbmod.status_counts(conn)
        q = dict(stats.get("queries") or {})
        conn.close()
        companies = int(stats["companies"])
        emails = int(stats["emails"])
        added_co = max(0, companies - self.base_companies)
        added_em = max(0, emails - self.base_emails)
        hours = max((time.time() - self.started) / 3600, 1e-6)
        with self._lock:
            fired = []
            while self._next_co and added_co >= self._next_co:
                fired.append(("companies", self._next_co))
                self._next_co += self.every
            while self._next_em and added_em >= self._next_em:
                fired.append(("emails", self._next_em))
                self._next_em += self.every
        if not fired:
            return
        pending = int(q.get("pending") or 0)
        running = int(q.get("running") or 0)
        done = int(q.get("done") or 0)
        for kind, milestone in fired:
            msg = (
                f"+{added_co} companies this run (DB {companies}) | "
                f"+{added_em} emails this run (DB {emails})\n"
                f"Queries done={done} pending={pending} running={running} | "
                f"{hours:.1f} h elapsed"
            )
            title = f"{self.label}: +{milestone} {kind}"
            self._log(title)
            ntfy_notify(title, msg, tags="chart_with_upwards_trend")

    def finished_notice(self, final: dict | None = None) -> None:
        if os.environ.get("NTFY_OUTER_WRAP"):
            return
        if final is None:
            conn = dbmod.connect(self.db_path)
            final = dbmod.status_counts(conn)
            conn.close()
        companies = int(final["companies"])
        emails = int(final["emails"])
        hours = max((time.time() - self.started) / 3600, 1e-6)
        msg = (
            f"+{companies - self.base_companies} companies "
            f"(DB {companies}) | +{emails - self.base_emails} emails (DB {emails})\n"
            f"{hours:.1f} h | queries={final.get('queries')}"
        )
        ntfy_notify(f"Finished: {self.label}", msg, tags="white_check_mark")
        self._log("finished")

    def failed_notice(self, exc: BaseException) -> None:
        ntfy_notify(
            f"Failed: {self.label}",
            f"{type(exc).__name__}: {exc}",
            tags="x",
            priority="high",
        )


def start_caffeinate() -> subprocess.Popen | None:
    if sys.platform != "darwin":
        return None
    try:
        return subprocess.Popen(
            ["caffeinate", "-dims", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None


def stop_caffeinate(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


# Search portals, not plain lists: profiles sit behind search, logins and rate limits
_LIST_PORTALS = (
    "wellfound.com", "angel.co", "crunchbase.com", "linkedin.com", "f6s.com", "tracxn.com",
    "dealroom.co", "pitchbook.com", "cbinsights.com", "seedtable.com", "vcbacked.co",
    "owler.com", "zoominfo.com", "apollo.io", "glassdoor.", "indeed.", "clutch.co",
    "goodfirms.co", "g2.com", "capterra.", "producthunt.com",
)

_GENERIC_ANCHORS = {"", "website", "visit website", "visit site", "read more", "learn more",
                    "more", "here", "click here", "link", "homepage", "home",
                    "visit official website", "official website", "visit our website", "go to website",
                    "upload cv", "send cv", "submit cv", "apply now", "view profile", "view details",
                    "contact us", "contact"}


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_queries(
    cities: list[str],
    industries: list[str],
    template: str | list[str],
    national_templates: list[str] | None = None,
    country: str = "",
    list_templates: list[str] | None = None,
    list_queries: list[str] | None = None,
) -> list[tuple]:
    """City x industry queries; national_templates add one country-wide query per industry
    (they match the phrases companies optimise their pages for). list_templates /
    list_queries find list & directory pages (kind 'list'); seeded first. A list query may be
    [query, city] so companies found on a city list keep that city."""
    templates = template if isinstance(template, list) else [template]
    out = []
    for q in list_queries or []:
        q, place = q if isinstance(q, (list, tuple)) else (q, country)
        out.append((q, place, "", "list"))
    for industry in industries:
        for t in list_templates or []:
            out.append((t.format(industry=industry, country=country), country, industry, "list"))
    for industry in industries:
        for t in national_templates or []:
            out.append((t.format(industry=industry, country=country), country, industry))
    for city in cities:
        for industry in industries:
            for t in templates:
                q = t.format(city=city, industry=industry, country=country)
                out.append((q, city, industry))
    return out


def _ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _collect_phones_for_company(
    conn,
    crawl_cfg: dict,
    *,
    company_id: int,
    company_name: str,
    url: str,
    log=None,
) -> int:
    """When crawl.collect_phones is set, crawl phones and mark the phone queue done."""
    if not company_id or not bool(crawl_cfg.get("collect_phones")):
        return 0
    phones_db.init_phone_schema(conn)
    phones_db.ensure_queue_row(conn, company_id)
    max_pages = int(crawl_cfg.get("max_phone_pages") or crawl_cfg.get("max_pages_per_site") or 4)
    max_phones = int(crawl_cfg.get("max_phones_per_company") or 10)
    timeout = float(crawl_cfg.get("timeout_seconds") or 12)
    phones, pages, err = crawl_site_for_phones(
        url, max_pages=max_pages, max_phones=max_phones, timeout=timeout,
    )
    if phones:
        phones_db.save_phones(conn, company_id, company_name or "", phones)
    if err == "no_website":
        status = "no_website"
    elif phones:
        status = "found"
    elif err:
        status = "failed"
    else:
        status = "none"
    phones_db.finish_company(
        conn, company_id, status, phones=len(phones), pages=pages, error=err,
    )
    if log and phones:
        log(f"PHONE  {company_name[:40]!r} | phones={len(phones)} pages={pages}")
    return len(phones)


def process_one_query(cfg: dict, db_path: Path, query_row, print_lock: threading.Lock) -> dict:
    qid = query_row["id"]
    query = query_row["query"]
    city = query_row["city"] or ""
    industry = query_row["industry"] or ""

    search_cfg = cfg.get("search") or {}
    crawl_cfg = cfg.get("crawl") or {}
    max_pages = int(search_cfg.get("max_pages") or 5)
    per_page = int(search_cfg.get("results_per_page") or 10)
    page_pause = search_cfg.get("pause_between_pages_seconds") or [1.5, 3.0]
    query_pause = search_cfg.get("pause_between_queries_seconds") or [2.0, 4.0]
    crawl_pages = int(crawl_cfg.get("max_pages_per_site") or 3)
    timeout = float(crawl_cfg.get("timeout_seconds") or 12)
    skip_known = bool(crawl_cfg.get("skip_known_domains", False))
    local_tld = (search_cfg.get("local_tld") or "").strip().lower()
    blocked_pause = search_cfg.get("blocked_cooldown_seconds") or [240, 420]
    kind = (query_row["kind"] if "kind" in query_row.keys() else None) or "search"
    max_list_links = int(crawl_cfg.get("max_companies_per_list") or 100)
    max_list_names = int(crawl_cfg.get("max_names_per_list") or 120)
    filter_local = bool(local_tld) and bool(search_cfg.get("filter_local_tld", True))
    keep_company_url = _company_url_filter(search_cfg)

    def log(msg: str) -> None:
        with print_lock:
            print(f"[{_ts()}] [Q{qid}] {msg}", flush=True)

    # site:.dk (etc.) forces local company domains; plain city queries return
    # directory sites (GoodFirms/Clutch) on many VPN/DDG backends.
    search_query = query
    if kind != "list" and local_tld and bool(search_cfg.get("append_site_tld", True)):
        tld_token = local_tld if local_tld.startswith(".") else f".{local_tld}"
        if f"site:{tld_token}" not in query.lower():
            search_query = f"{query} site:{tld_token}"

    log(f"START  {search_query}")
    conn = dbmod.connect(db_path)
    companies_added = 0
    emails_added = 0
    results_found = 0
    err = None
    try:
        engines = search_cfg.get("engines")
        hits = multi_search.search(
            search_query,
            max_results=max_pages * per_page,
            region=search_cfg.get("region"),
            engines=tuple(engines) if engines else None,
            rotate=not search_cfg.get("fixed_engine_order", False),
            log=log,
        )
    except SearchBlocked as exc:
        dbmod.requeue_query(conn, qid, f"blocked: {exc}")
        conn.close()
        wait_s = random.uniform(float(blocked_pause[0]), float(blocked_pause[-1]))
        log(f"BLOCKED search error — requeued, cooling down {wait_s:.0f}s | {exc}")
        time.sleep(wait_s)
        return {"query_id": qid, "results": 0, "companies": 0, "emails": 0,
                "error": "blocked"}
    except Exception as exc:
        hits = []
        err = str(exc)

    try:
        if err:
            raise RuntimeError(err)
        # List pages may live on any site; the TLD filter applies to the companies they link to
        if kind != "list" and filter_local:
            before = len(hits)
            hits = [h for h in hits if keep_company_url(h["url"])]
            if before and not hits:
                log(f"SERP   {before} URLs but 0 on {local_tld} after filter")
        # job boards / directories (e.g. bayt.com) are not companies to crawl
        skip_sites = tuple(search_cfg.get("skip_sites") or ())
        if skip_sites:
            hits = [h for h in hits
                    if not any(s in dbmod.domain_from_url(h["url"]) for s in skip_sites)]
        results_found = len(hits)
        local_note = f" | local {local_tld}: {results_found}" if local_tld else ""
        log(f"SERP   {results_found} URLs (target up to {max_pages * per_page}){local_note}")

        if kind == "list":
            targets, seen_domains = [], set()
            # obscure lists rarely say the country in their title: check the page text instead
            words = search_cfg.get("list_page_keywords") or None
            portals = _LIST_PORTALS + tuple(search_cfg.get("skip_list_sites") or ())
            hits = [h for h in hits
                    if not any(p in dbmod.domain_from_url(h["url"]) for p in portals)]
            for hit in hits:
                found = extract_company_links(hit["url"], timeout=timeout, must_mention=words)
                links = [
                    l for l in found
                    if l["url"] and keep_company_url(l["url"]) and not multi_search._is_skip_url(l["url"])
                    and not any(s in dbmod.domain_from_url(l["url"]) for s in skip_sites)
                ][:max_list_links]
                names = [l["title"] for l in found if not l["url"]][:max_list_names]
                # name-only entries wait until every list query's linked companies are crawled
                queued = dbmod.queue_list_names(conn, names, f"{query} | list: {hit['url']}",
                                                city, industry) if names else 0
                log(f"LIST   {hit['url'][:70]} | company links={len(links)}"
                    + (f" | names queued for later={queued} (of {len(names)})" if names else ""))
                for l in links:
                    d = dbmod.domain_from_url(l["url"])
                    if d in seen_domains:
                        continue
                    seen_domains.add(d)
                    title = l["title"] if l["title"].lower() not in _GENERIC_ANCHORS else ""
                    targets.append({"url": l["url"], "title": title,
                                    "source": f"{query} | list: {hit['url']}"})
        else:
            targets = [{"url": h["url"], "title": h.get("title") or "", "source": query}
                       for h in hits]

        for hit in targets:
            url = hit["url"]
            name = hit.get("title") or ""
            if skip_known and dbmod.company_exists(conn, url):
                continue
            try:
                found_emails = crawl_site_for_emails(
                    url, max_pages=crawl_pages, timeout=timeout
                )
                company_id, is_new = dbmod.upsert_company(
                    conn,
                    name=name,
                    website=url,
                    city=city,
                    industry=industry,
                    source_query=hit["source"],
                )
                if is_new:
                    companies_added += 1
                n = dbmod.insert_emails(conn, company_id, found_emails, url)
                emails_added += n
                _collect_phones_for_company(
                    conn, crawl_cfg,
                    company_id=company_id, company_name=name or "", url=url, log=log,
                )
                conn.commit()
                if found_emails:
                    log(
                        f"SITE   {name[:40]!r} | {url[:60]} | "
                        f"emails={len(found_emails)} new_rows={n}"
                    )
            except Exception as exc:
                log(f"SITE ERR {url[:60]} | {exc}")

        lo, hi = float(query_pause[0]), float(query_pause[-1])
        time.sleep(random.uniform(lo, hi))
    except Exception as exc:
        err = str(exc)
        log(f"FAIL   {err}")
    finally:
        dbmod.mark_query_done(
            conn,
            qid,
            results_found=results_found,
            companies_added=companies_added,
            emails_added=emails_added,
            error=err,
        )
        conn.close()

    log(
        f"DONE   results={results_found} companies+={companies_added} "
        f"emails+={emails_added}" + (f" err={err}" if err else "")
    )
    return {
        "query_id": qid,
        "results": results_found,
        "companies": companies_added,
        "emails": emails_added,
        "error": err,
    }


def _company_url_filter(search_cfg: dict):
    local_tld = (search_cfg.get("local_tld") or "").strip().lower()
    filter_local = bool(local_tld) and bool(search_cfg.get("filter_local_tld", True))

    def keep_company_url(url: str) -> bool:
        if not filter_local:
            return True
        if search_cfg.get("keep_generic_tlds"):
            # local + .com/.io/.school etc.; drop only other countries' ccTLDs
            return not multi_search._foreign_cc_tld(url, [local_tld])
        return dbmod.domain_from_url(url).endswith(local_tld)

    return keep_company_url


def process_one_list_name(cfg: dict, db_path: Path, row, known_names: set, print_lock: threading.Lock) -> str:
    """Find the website for one name-only list entry, then crawl it like a linked company."""
    search_cfg = cfg.get("search") or {}
    crawl_cfg = cfg.get("crawl") or {}
    local_tld = (search_cfg.get("local_tld") or "").strip().lower()
    keep_company_url = _company_url_filter(search_cfg)
    key, name = row["name_key"], row["name"]

    def log(msg: str) -> None:
        with print_lock:
            print(f"[{_ts()}] [NAME] {msg}", flush=True)

    conn = dbmod.connect(db_path)
    try:
        if key in known_names:
            dbmod.finish_list_name(conn, key, "known")
            return "known"
        try:
            site = multi_search.find_company_website(
                name,
                multi_search.company_query(name, cfg.get("country") or ""),
                [local_tld] if local_tld else None,
                max_wait=600,
                log=log,
            )
        except SearchBlocked as exc:
            conn.execute("UPDATE list_names SET status = 'pending' WHERE name_key = ?", (key,))
            conn.commit()
            blocked_pause = search_cfg.get("blocked_cooldown_seconds") or [240, 420]
            wait_s = random.uniform(float(blocked_pause[0]), float(blocked_pause[-1]))
            log(f"BLOCKED {name!r} — requeued, cooling down {wait_s:.0f}s | {exc}")
            time.sleep(wait_s)
            return "blocked"
        if not site or not keep_company_url(site) or multi_search._is_skip_url(site):
            dbmod.finish_list_name(conn, key, "not_found")
            return "not_found"
        if bool(crawl_cfg.get("skip_known_domains", False)) and dbmod.company_exists(conn, site):
            dbmod.finish_list_name(conn, key, "known", site)
            return "known"
        found_emails = crawl_site_for_emails(
            site,
            max_pages=int(crawl_cfg.get("max_pages_per_site") or 3),
            timeout=float(crawl_cfg.get("timeout_seconds") or 12),
        )
        company_id, _ = dbmod.upsert_company(
            conn, name=name, website=site, city=row["city"] or "",
            industry=row["industry"] or "", source_query=row["source"],
        )
        n = dbmod.insert_emails(conn, company_id, found_emails, site)
        _collect_phones_for_company(
            conn, crawl_cfg,
            company_id=company_id, company_name=name or "", url=site, log=log,
        )
        conn.commit()
        dbmod.finish_list_name(conn, key, "found", site)
        known_names.add(key)
        log(f"SITE   {name[:40]!r} | {site[:60]} | emails={len(found_emails)} new_rows={n}")
        return "found"
    except Exception as exc:
        dbmod.finish_list_name(conn, key, "not_found")
        log(f"ERR    {name[:40]!r} | {exc}")
        return "error"
    finally:
        conn.close()


def name_worker_loop(
    cfg: dict,
    db_path: Path,
    known_names: set,
    print_lock: threading.Lock,
    stop_flag: threading.Event,
    progress: NtfyProgress | None = None,
):
    while not stop_flag.is_set():
        conn = dbmod.connect(db_path)
        row = dbmod.claim_next_list_name(conn)
        conn.close()
        if row is None:
            return
        process_one_list_name(cfg, db_path, row, known_names, print_lock)
        if progress:
            progress.check()


def worker_loop(
    cfg: dict,
    db_path: Path,
    print_lock: threading.Lock,
    stop_flag: threading.Event,
    progress: NtfyProgress | None = None,
):
    # configs without list settings leave list queries to the list runs
    has_lists = bool(cfg.get("list_queries") or cfg.get("list_query_templates"))
    claim_kind = cfg.get("only_kind") or (None if has_lists else "search")
    while not stop_flag.is_set():
        conn = dbmod.connect(db_path)
        row = dbmod.claim_next_query(conn, kind=claim_kind)
        conn.close()
        if row is None:
            return
        process_one_query(cfg, db_path, row, print_lock)
        if progress:
            progress.check()


def run_scrape(cfg: dict, country_dir: Path, *, workers: int | None = None, init_only: bool = False, status_only: bool = False):
    country_dir = Path(country_dir)
    db_rel = ((cfg.get("database") or {}).get("path") or "data/companies.db").strip()
    db_path = Path(db_rel)
    if not db_path.is_absolute():
        db_path = country_dir / db_path

    cities_file = country_dir / (cfg.get("cities_file") or "cities.json")
    industries_file = Path(cfg.get("industries_file") or "../shared/industries.json")
    if not industries_file.is_absolute():
        industries_file = (country_dir / industries_file).resolve()

    # [] = no city x industry queries (list-only runs)
    template = cfg["query_template"] if "query_template" in cfg else "{industry} companies in {city}"
    n_workers = int(workers if workers is not None else (cfg.get("workers") or 8))

    conn = dbmod.connect(db_path)
    dbmod.init_schema(conn)
    if bool((cfg.get("crawl") or {}).get("collect_phones")):
        phones_db.init_phone_schema(conn)
    reclaimed = dbmod.reclaim_stale_running(conn)
    if reclaimed:
        print(f"[{_ts()}] Requeued {reclaimed} interrupted running queries → pending")
    dbmod.reclaim_stale_list_names(conn)

    if status_only:
        stats = dbmod.status_counts(conn)
        conn.close()
        print(json.dumps(stats, indent=2))
        return

    cities = load_json(cities_file)
    industries = load_json(industries_file)
    queries = build_queries(
        cities,
        industries,
        template,
        national_templates=cfg.get("national_query_templates"),
        country=cfg.get("country") or "",
        list_templates=cfg.get("list_query_templates"),
        list_queries=cfg.get("list_queries"),
    )
    inserted = dbmod.seed_queries(conn, queries)
    stats = dbmod.status_counts(conn)
    conn.close()

    print("=" * 70)
    print(f"[{_ts()}] Europe scrape — {cfg.get('country') or country_dir.name}")
    print(f"[{_ts()}] Cities={len(cities)} industries={len(industries)} "
          f"queries={len(queries)} (newly seeded={inserted})")
    print(f"[{_ts()}] DB={db_path}")
    print(f"[{_ts()}] Queue: {stats.get('queries')}")
    print(f"[{_ts()}] Workers={n_workers} | search: "
          f"{', '.join(multi_search.DEFAULT_ENGINES)} (no Google/Bing/DuckDuckGo), up to "
          f"{int((cfg.get('search') or {}).get('max_pages', 5)) * int((cfg.get('search') or {}).get('results_per_page', 10))}"
          f" results/query")
    print("=" * 70)

    if init_only:
        print("[Init] Queries seeded. Exiting (--init-only).")
        return

    use_caffeine = bool(cfg.get("caffeinate", True))
    caf = start_caffeinate() if use_caffeine else None
    if caf:
        print(f"[{_ts()}] macOS caffeinate active (lid can stay closed on AC power)")

    print_lock = threading.Lock()
    stop_flag = threading.Event()
    progress_every = int(cfg.get("progress_every") or cfg.get("ntfy_every") or 1000)
    label = f"{cfg.get('country') or country_dir.name} " + ("scrape" if "investor" in str(cfg.get('country', '')).lower() else "employer scrape")
    progress = NtfyProgress(
        label, db_path, every=progress_every, print_lock=print_lock,
    )
    progress.started_notice(
        f"Workers={n_workers} | newly seeded={inserted} | queue={stats.get('queries')}"
    )
    try:
        with ThreadPoolExecutor(max_workers=max(1, n_workers)) as pool:
            futs = [
                pool.submit(worker_loop, cfg, db_path, print_lock, stop_flag, progress)
                for _ in range(max(1, n_workers))
            ]
            for fut in as_completed(futs):
                try:
                    fut.result()
                except Exception as exc:
                    with print_lock:
                        print(f"[{_ts()}] Worker crashed: {exc}", flush=True)
                    progress.failed_notice(exc)

        # Phase 2: name-only list entries (each needs its own website search)
        conn = dbmod.connect(db_path)
        pending_names = dbmod.list_name_counts(conn).get("pending", 0)
        known_names = dbmod.known_company_name_keys(conn)
        conn.close()
        if pending_names:
            print("=" * 70)
            print(f"[{_ts()}] Linked lists done. Looking up {pending_names} name-only list entries "
                  f"(skipping {len(known_names)} company names already in DB)")
            print("=" * 70)
            with ThreadPoolExecutor(max_workers=max(1, n_workers)) as pool:
                futs = [
                    pool.submit(
                        name_worker_loop, cfg, db_path, known_names, print_lock, stop_flag, progress,
                    )
                    for _ in range(max(1, n_workers))
                ]
                for fut in as_completed(futs):
                    try:
                        fut.result()
                    except Exception as exc:
                        with print_lock:
                            print(f"[{_ts()}] Name worker crashed: {exc}", flush=True)
                        progress.failed_notice(exc)
    except Exception as exc:
        progress.failed_notice(exc)
        raise
    finally:
        stop_caffeinate(caf)

    conn = dbmod.connect(db_path)
    final = dbmod.status_counts(conn)
    names = dbmod.list_name_counts(conn)
    conn.close()
    print("=" * 70)
    print(f"[{_ts()}] Finished.")
    print(f"[{_ts()}] Companies={final['companies']} emails={final['emails']}")
    print(f"[{_ts()}] Queries={final['queries']}")
    if names:
        print(f"[{_ts()}] Name-only list entries={names}")
    print("=" * 70)
    progress.finished_notice(final)
