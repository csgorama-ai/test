#!/usr/bin/env python3
"""
Startup LIST scrape for every country: find pages that list startups / young
companies ("list of startups in Germany", "Top startups in Munich", accelerator
portfolios, award finalists, ecosystem maps, local-language lists), then crawl
every company website those pages link to (or print) for contact emails.

  - queries per country and per major city (more cities for bigger industrial
    bases); wording + local language in shared/startup_list_countries.json
  - search: Bing first (finds list pages best; low volume, slow pacing), then
    Yandex, Brave Search API (when keysai/brave_search_key.json has a key),
    Seznam / Brave / Mojeek as fallback (Jobs/multi_search.py)
  - a list page is only used when its text mentions the country / its cities
  - company sites from other countries' ccTLDs are dropped; .com/.io/... kept
  - results go into each country's companies_*.db, so the country GCC sender
    picks them up; only 'list' queries are processed by this run

Re-runnable: queries are seeded once (unique text) and resume where they stopped.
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

LISTS_FILE = SCRAPE_ROOT / "shared" / "startup_list_countries.json"

OVERRIDES = {
    # Single gentle process: enough cooling to run for days without IP bans.
    "workers": 1,
    "only_kind": "list",
    "query_template": [],
    "national_query_templates": None,
    "list_query_templates": None,
    "progress_every": 1000,  # ntfy after every 1000 new companies or emails
    "search": {
        "engines": ["bing", "yandex", "brave_api", "seznam", "brave", "mojeek"],
        "fixed_engine_order": True,
        "max_pages": 2,
        "results_per_page": 10,
        "append_site_tld": False,
        "keep_generic_tlds": True,
        "pause_between_queries_seconds": [15.0, 30.0],
        "blocked_cooldown_seconds": [240, 420],
    },
    "crawl": {
        "max_pages_per_site": 2,
        "timeout_seconds": 12,
        "skip_known_domains": True,
        "max_companies_per_list": 150,
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def load_lists() -> dict:
    with open(LISTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def country_cities(country: str, spec: dict, cfg: dict) -> list[str]:
    with open(SCRAPE_ROOT / country / (cfg.get("cities_file") or "cities.json"), "r", encoding="utf-8") as f:
        cities = json.load(f)[: int(spec.get("cities") or 5)]
    for c in spec.get("extra_cities") or []:
        if c not in cities:
            cities.append(c)
    return cities


def build_list_queries(lists: dict, spec: dict, cities: list[str]) -> list[str]:
    place, demonym = spec["place"], spec["demonym"]
    out = [t.format(place=place, demonym=demonym) for t in lists["country_templates"]]
    out += list(spec.get("local_queries") or [])
    for city in cities:
        out += [t.format(place=city) for t in lists["city_templates"]]
        out += [t.format(city=city) for t in spec.get("local_city_templates") or []]
    return list(dict.fromkeys(out))


def build_config(country: str, lists: dict) -> tuple[dict, list[str]]:
    spec = lists["countries"][country]
    with open(SCRAPE_ROOT / country / "config.json", "r", encoding="utf-8") as f:
        cfg = copy.deepcopy(json.load(f))
    cities = country_cities(country, spec, cfg)
    for key in (
        "workers", "only_kind", "query_template", "national_query_templates",
        "list_query_templates", "progress_every",
    ):
        cfg[key] = OVERRIDES[key]
    cfg.setdefault("search", {}).update(OVERRIDES["search"])
    cfg["search"]["region"] = spec.get("region")
    cfg["search"]["local_tld"] = spec.get("tld") or ""
    cfg["search"]["filter_local_tld"] = bool(spec.get("tld"))
    cfg["search"]["list_page_keywords"] = list(spec.get("mention") or []) + [c.lower() for c in cities]
    cfg.setdefault("crawl", {}).update(OVERRIDES["crawl"])
    cfg["list_queries"] = build_list_queries(lists, spec, cities)
    return cfg, cities


def db_path_for(country: str, cfg: dict) -> Path:
    rel = ((cfg.get("database") or {}).get("path") or "data/companies.db").strip()
    path = Path(rel)
    return path if path.is_absolute() else SCRAPE_ROOT / country / path


def list_status(path: Path) -> dict:
    conn = dbmod.connect(path)
    dbmod.init_schema(conn)
    rows = conn.execute(
        "SELECT status, COUNT(*) FROM search_queries WHERE kind = 'list' GROUP BY status"
    ).fetchall()
    added = conn.execute(
        "SELECT COUNT(*) FROM companies WHERE source_query LIKE '%| list: %'"
    ).fetchone()[0]
    names = dbmod.list_name_counts(conn)
    conn.close()
    return {"queries": {r[0]: r[1] for r in rows}, "companies_from_lists": added, "names": names}


def main() -> int:
    lists = load_lists()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--countries", nargs="*", default=None,
        help=f"Subset of: {', '.join(lists['countries'])}",
    )
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show list-query progress per country and exit")
    parser.add_argument("--init-only", action="store_true", help="Seed list queries and exit")
    args = parser.parse_args()

    countries = args.countries or list(lists["countries"])
    unknown = [c for c in countries if c not in lists["countries"]]
    if unknown:
        print(f"Unknown countries: {unknown}")
        return 2

    print("=" * 72)
    print(" Startup LIST scrape (Bing first, then Yandex / Brave API / Seznam / Brave / Mojeek)")
    print(f" Started  : {utc_now()}")
    print(f" Countries: {', '.join(countries)}")
    print("=" * 72)

    if args.status:
        for c in countries:
            cfg, cities = build_config(c, lists)
            path = db_path_for(c, cfg)
            if not path.exists():
                print(f"  {c:15} no DB yet")
                continue
            st = list_status(path)
            print(f"  {c:15} list queries={len(cfg['list_queries'])} cities={len(cities)} "
                  f"queue={st['queries']} companies from lists={st['companies_from_lists']}")
        return 0

    summary = []
    for country in countries:
        country_dir = SCRAPE_ROOT / country
        if not (country_dir / "config.json").is_file():
            print(f"[{utc_now()}] SKIP {country}: missing config.json")
            continue
        cfg, cities = build_config(country, lists)
        if args.workers is not None:
            cfg["workers"] = args.workers
        print(f"\n[{utc_now()}] START {country} | list queries={len(cfg['list_queries'])} "
              f"| cities={', '.join(cities)}")
        try:
            run_scrape(cfg, country_dir, init_only=args.init_only)
            summary.append((country, "ok"))
        except Exception as exc:
            print(f"[{utc_now()}] {country} FAILED: {exc}")
            summary.append((country, f"failed: {exc}"))

    print("\n" + "=" * 72)
    print(" Startup list scrape finished")
    for country, result in summary:
        print(f"  {country}: {result}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
