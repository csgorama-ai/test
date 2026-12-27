#!/usr/bin/env python3
"""
Re-scrape Europe countries whose results went bad after DuckDuckGo started
blocking (from ~24 Sep: ddgs "auto" silently switched to engines that ignore
city/country, so companies were mostly non-local junk).

Safer settings than the first pass:
  - search rotates Seznam / Brave / Mojeek (Jobs/multi_search.py); Google,
    Bing and DuckDuckGo are not used; country region, local-TLD filter
  - blocked/timeout searches are requeued with a cooldown, not marked done
  - 2 workers, 15-30s pauses between queries (first pass got IP-banned)
  - skip websites already crawled for that country
  - focused: top 10 cities x 80 GCC-relevant industries (~800 per country);
    the other queries stay as they are

Each country's queries are re-queued ONCE (tracked in scrape_meta), so the
launcher can be stopped and started again and it resumes where it left off.
The preflight checks that at least one search engine answers on this network.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRAPE_ROOT = Path(__file__).resolve().parent
if str(SCRAPE_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRAPE_ROOT))

from shared import db as dbmod  # noqa: E402
from shared.scrape_engine import run_scrape  # noqa: E402
import multi_search  # noqa: E402  (Jobs/ is put on sys.path by scrape_engine)

REQUEUE_META_KEY = "rescrape_v1_requeued"
TOP_CITIES = 10
GCC_INDUSTRIES_FILE = SCRAPE_ROOT / "shared" / "industries_gcc.json"

# country folder -> (ddgs region, local TLD)
RESCRAPE_COUNTRIES = {
    "Denmark": ("dk-da", ".dk"),
    "Belgium": ("be-nl", ".be"),
    "Finland": ("fi-fi", ".fi"),
    "Germany": ("de-de", ".de"),
    "France": ("fr-fr", ".fr"),
    "Spain": ("es-es", ".es"),
    "Ireland": ("ie-en", ".ie"),
    "Netherlands": ("nl-nl", ".nl"),
    "Italy": ("it-it", ".it"),
    "Portugal": ("pt-pt", ".pt"),
    "Hungary": ("hu-hu", ".hu"),
    "Romania": ("ro-ro", ".ro"),
}

OVERRIDES = {
    # Parallel searches get rate-limited hard on VPN; 1 worker is reliable.
    "workers": 1,
    "search": {
        "strict": True,
        "html_fallback": False,
        "append_site_tld": True,
        "filter_local_tld": True,
        "pause_between_queries_seconds": [15.0, 30.0],
        "blocked_cooldown_seconds": [240, 420],
    },
    "crawl": {
        "skip_known_domains": True,
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def build_config(country: str) -> dict:
    country_dir = SCRAPE_ROOT / country
    with open(country_dir / "config.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)
    region, tld = RESCRAPE_COUNTRIES[country]
    cfg = copy.deepcopy(cfg)
    cfg["workers"] = OVERRIDES["workers"]
    cfg.setdefault("search", {}).update(OVERRIDES["search"])
    cfg["search"]["region"] = region
    cfg["search"]["local_tld"] = tld
    cfg.setdefault("crawl", {}).update(OVERRIDES["crawl"])
    return cfg


def db_path_for(country: str, cfg: dict) -> Path:
    rel = ((cfg.get("database") or {}).get("path") or "data/companies.db").strip()
    path = Path(rel)
    return path if path.is_absolute() else SCRAPE_ROOT / country / path


def focus_lists(country: str, cfg: dict) -> tuple[list[str], list[str]]:
    country_dir = SCRAPE_ROOT / country
    with open(country_dir / (cfg.get("cities_file") or "cities.json"), "r", encoding="utf-8") as f:
        cities = json.load(f)[:TOP_CITIES]
    with open(GCC_INDUSTRIES_FILE, "r", encoding="utf-8") as f:
        industries = json.load(f)
    return cities, industries


def requeue_once(country: str, db_path: Path, cities: list[str], industries: list[str]) -> int:
    conn = dbmod.connect(db_path)
    try:
        dbmod.init_schema(conn)
        if dbmod.get_meta(conn, REQUEUE_META_KEY):
            return 0
        city_ph = ",".join("?" * len(cities))
        ind_ph = ",".join("?" * len(industries))
        cur = conn.execute(
            f"""
            UPDATE search_queries
            SET status = 'pending', started_at = NULL, last_error = NULL
            WHERE status IN ('done', 'failed')
              AND city IN ({city_ph}) AND industry IN ({ind_ph})
            """,
            (*cities, *industries),
        )
        conn.commit()
        dbmod.set_meta(conn, REQUEUE_META_KEY, utc_now())
        return int(cur.rowcount or 0)
    finally:
        conn.close()


def preflight(country: str) -> bool:
    region, tld = RESCRAPE_COUNTRIES[country]
    query = f"software companies in {country} site:{tld}"
    try:
        hits = multi_search.search(query, max_results=10, region=region, log=print)
    except multi_search.SearchBlocked as exc:
        print(f"[Preflight] Search BLOCKED on this network: {exc}")
        return False
    n_local = sum(1 for h in hits if dbmod.domain_from_url(h["url"]).endswith(tld))
    print(f"[Preflight] {query!r}: {len(hits)} results, {n_local} on {tld}")
    return n_local > 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--countries", nargs="*", default=None,
        help=f"Subset of: {', '.join(RESCRAPE_COUNTRIES)}",
    )
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show queue per country and exit")
    args = parser.parse_args()

    countries = args.countries or list(RESCRAPE_COUNTRIES)
    unknown = [c for c in countries if c not in RESCRAPE_COUNTRIES]
    if unknown:
        print(f"Unknown countries: {unknown}")
        return 2

    print("=" * 72)
    print(" Europe RE-SCRAPE (Seznam/Brave/Mojeek, country region, requeue on block)")
    print(f" Started  : {utc_now()}")
    print(f" Countries: {', '.join(countries)}")
    print("=" * 72)

    if args.status:
        for c in countries:
            cfg = build_config(c)
            path = db_path_for(c, cfg)
            if not path.exists():
                print(f"  {c:12} no DB yet")
                continue
            cities, industries = focus_lists(c, cfg)
            conn = dbmod.connect(path)
            st = dbmod.status_counts(conn)
            flag = dbmod.get_meta(conn, REQUEUE_META_KEY)
            focused = conn.execute(
                f"SELECT COUNT(*) FROM search_queries WHERE city IN "
                f"({','.join('?' * len(cities))}) AND industry IN "
                f"({','.join('?' * len(industries))})",
                (*cities, *industries),
            ).fetchone()[0]
            conn.close()
            print(f"  {c:12} focused={focused} queries={st['queries']} "
                  f"requeued={flag or 'not yet'}")
        return 0

    if not preflight(countries[0]):
        print("Switch to another internet connection (e.g. phone hotspot) and run again.")
        return 3

    summary = []
    for country in countries:
        country_dir = SCRAPE_ROOT / country
        if not (country_dir / "config.json").is_file():
            print(f"[{utc_now()}] SKIP {country}: missing config.json")
            continue
        cfg = build_config(country)
        if args.workers is not None:
            cfg["workers"] = args.workers
        if not db_path_for(country, cfg).exists():
            print(f"[{utc_now()}] SKIP {country}: first-pass scrape has not run yet")
            continue
        cities, industries = focus_lists(country, cfg)
        n = requeue_once(country, db_path_for(country, cfg), cities, industries)
        print(f"\n[{utc_now()}] START {country} | re-queued this time: {n} | "
              f"region={cfg['search']['region']} local={cfg['search']['local_tld']}")
        try:
            run_scrape(cfg, country_dir)
            summary.append((country, "ok"))
        except Exception as exc:
            print(f"[{utc_now()}] {country} FAILED: {exc}")
            summary.append((country, f"failed: {exc}"))

    print("\n" + "=" * 72)
    print(" Re-scrape finished")
    for country, result in summary:
        print(f"  {country}: {result}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
