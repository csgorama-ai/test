"""Investor-only scrape for many countries, one country at a time (user, 2026-12-13).
For each country: creates investor_scrape/<Country>/ (config, cities, scrape.py, own DB data/investors_<country>.db),
runs the shared scrape engine (8 investor types x the country's investor cities, human pace: one worker,
6-15 s between page loads), then sorts the results with shared/classify_investors.py (investor / incubator / other).
Resume-safe: finished searches are not repeated; Ctrl+C stops, the next run continues.
2026-12-14 (user, after a Mac restart re-sent "Finished: Germany ... +0" for every finished country): a country with
nothing left to do (every search done, every organisation classified, every investor site visited) is skipped
completely, so its scrape is not started and sends no message. --redo-finished runs them anyway.

    python3 run_countries.py                         # all countries below, in this order
    python3 run_countries.py United_States Singapore # only these
    python3 run_countries.py --status                # progress of every country
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = "/Users/sandeepjain/Downloads/Claudes/.venv/bin/python"
CLASSIFY_PY = "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"   # has the DeepSeek helper's packages
TEMPLATE_CFG = HERE / "India" / "config.json"
TEMPLATE_SCRAPE = HERE / "India" / "scrape.py"

# country folder -> (name used in the search phrase, code, investor cities)
COUNTRIES = {
    "India": ("India", "IN", ["Bengaluru", "Mumbai", "Delhi", "Gurugram", "Pune", "Hyderabad", "Chennai", "Noida", "Ahmedabad",
                              "Kolkata", "Jaipur", "Chandigarh", "Kochi", "Indore", "Coimbatore", "Lucknow", "Bhubaneswar",
                              "Thiruvananthapuram", "Nagpur", "Surat", "Vadodara", "Visakhapatnam", "Mysuru", "Goa",
                              "Bhopal", "Mangaluru", "Navi Mumbai", "Thane", "Gandhinagar", "Madurai"]),
    "United_States": ("United States", "US", ["San Francisco", "Palo Alto", "Menlo Park", "New York", "Boston", "Los Angeles",
                                              "Seattle", "Austin", "Chicago", "Miami", "Washington DC", "San Diego", "Denver", "Atlanta", "Philadelphia", "Pittsburgh", "Salt Lake City", "Raleigh", "Dallas", "Houston", "Minneapolis", "Detroit"]),
    "United_Kingdom": ("United Kingdom", "GB", ["London", "Cambridge", "Oxford", "Manchester", "Edinburgh", "Bristol",
                                               "Birmingham", "Leeds", "Glasgow", "Belfast", "Cardiff", "Newcastle", "Nottingham"]),
    "Singapore": ("Singapore", "SG", ["Singapore"]),
    "United_Arab_Emirates": ("UAE", "AE", ["Dubai", "Abu Dhabi", "Sharjah"]),
    "Saudi_Arabia": ("Saudi Arabia", "SA", ["Riyadh", "Jeddah", "Dammam"]),
    "Qatar": ("Qatar", "QA", ["Doha"]),
    "Bahrain": ("Bahrain", "BH", ["Manama"]),
    "Germany": ("Germany", "DE", ["Berlin", "Munich", "Hamburg", "Frankfurt", "Cologne", "Stuttgart", "Dusseldorf", "Karlsruhe"]),
    "France": ("France", "FR", ["Paris", "Lyon"]),
    "Netherlands": ("Netherlands", "NL", ["Amsterdam", "Rotterdam", "Eindhoven"]),
    "Switzerland": ("Switzerland", "CH", ["Zurich", "Geneva", "Lausanne"]),
    "Canada": ("Canada", "CA", ["Toronto", "Vancouver", "Montreal", "Waterloo", "Calgary", "Ottawa"]),
    "Australia": ("Australia", "AU", ["Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide"]),
    "Israel": ("Israel", "IL", ["Tel Aviv", "Jerusalem", "Haifa"]),
    "Japan": ("Japan", "JP", ["Tokyo"]),
    "Hong_Kong": ("Hong Kong", "HK", ["Hong Kong"]),
    # added 2026-12-13 (maximum coverage)
    "Sweden": ("Sweden", "SE", ["Stockholm", "Gothenburg", "Malmo"]),
    "Norway": ("Norway", "NO", ["Oslo", "Bergen"]),
    "Denmark": ("Denmark", "DK", ["Copenhagen", "Aarhus"]),
    "Finland": ("Finland", "FI", ["Helsinki", "Espoo"]),
    "Ireland": ("Ireland", "IE", ["Dublin", "Cork"]),
    "Spain": ("Spain", "ES", ["Madrid", "Barcelona", "Valencia"]),
    "Italy": ("Italy", "IT", ["Milan", "Rome", "Turin"]),
    "Belgium": ("Belgium", "BE", ["Brussels", "Antwerp", "Ghent"]),
    "Austria": ("Austria", "AT", ["Vienna"]),
    "Poland": ("Poland", "PL", ["Warsaw", "Krakow"]),
    "Estonia": ("Estonia", "EE", ["Tallinn"]),
    "Luxembourg": ("Luxembourg", "LU", ["Luxembourg"]),
    "Portugal": ("Portugal", "PT", ["Lisbon", "Porto"]),
    "South_Korea": ("South Korea", "KR", ["Seoul"]),
    "Taiwan": ("Taiwan", "TW", ["Taipei"]),
    "Indonesia": ("Indonesia", "ID", ["Jakarta"]),
    "Malaysia": ("Malaysia", "MY", ["Kuala Lumpur"]),
    "Vietnam": ("Vietnam", "VN", ["Ho Chi Minh City", "Hanoi"]),
    "Philippines": ("Philippines", "PH", ["Manila"]),
    "Thailand": ("Thailand", "TH", ["Bangkok"]),
    "New_Zealand": ("New Zealand", "NZ", ["Auckland", "Wellington"]),
    "South_Africa": ("South Africa", "ZA", ["Cape Town", "Johannesburg"]),
    "Nigeria": ("Nigeria", "NG", ["Lagos"]),
    "Kenya": ("Kenya", "KE", ["Nairobi"]),
    "Egypt": ("Egypt", "EG", ["Cairo"]),
    "Brazil": ("Brazil", "BR", ["Sao Paulo"]),
    "Mexico": ("Mexico", "MX", ["Mexico City"]),
    "Kuwait": ("Kuwait", "KW", ["Kuwait City"]),
    "Oman": ("Oman", "OM", ["Muscat"]),
}


def prepare(folder: str) -> Path:
    name, code, cities = COUNTRIES[folder]
    d = HERE / folder
    (d / "data").mkdir(parents=True, exist_ok=True)
    (d / "logs").mkdir(exist_ok=True)
    cfg = json.loads(TEMPLATE_CFG.read_text())
    cfg.update({"country": f"{name} investors", "country_code": code, "hq_country": name,
                "database": {"path": f"data/investors_{folder.lower()}.db"}, "cities_file": "cities.json",
                "query_template": "{industry} in {city} " + (name if name not in cities else "")})
    cfg["query_template"] = cfg["query_template"].strip()
    (d / "config.json").write_text(json.dumps(cfg, indent=2))
    (d / "cities.json").write_text(json.dumps(cities, indent=1))
    (d / "scrape.py").write_text(TEMPLATE_SCRAPE.read_text().replace("India investors", f"{name} investors"))
    return d


def status(folder: str) -> str:
    db = HERE / folder / "data" / f"investors_{folder.lower()}.db"
    if not db.exists():
        return "not started"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    q = dict(con.execute("select status, count(*) from search_queries group by 1").fetchall())
    orgs = con.execute("select count(*) from companies").fetchone()[0]
    em = con.execute("select count(*) from emails").fetchone()[0]
    try:
        cls = dict(con.execute("select class, count(*) from classification group by 1").fetchall())
    except Exception:
        cls = {}
    return (f"searches {q.get('done', 0)}/{sum(q.values())}, organisations {orgs}, emails {em}, "
            f"investors {cls.get('investor', '-')}, incubators {cls.get('incubator', '-')}")


def finished(folder: str) -> bool:
    """True when the country has nothing left: all expected searches stored and done, every organisation classified,
    and no investor / incubator site left for the second pass (same selection as shared/deep_crawl.py)."""
    import re
    db = HERE / folder / "data" / f"investors_{folder.lower()}.db"
    if not db.exists():
        return False
    try:
        types = json.loads((HERE / "shared" / "investor_types.json").read_text())
        n_types = len(types if isinstance(types, list) else types.get("types", types))
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        q = dict(con.execute("select status, count(*) from search_queries group by 1").fetchall())
        if sum(q.values()) < len(COUNTRIES[folder][2]) * n_types or q.get("done", 0) < sum(q.values()):
            return False
        if con.execute("select count(*) from companies where id not in "
                       "(select company_id from classification)").fetchone()[0]:
            return False
        sys.path.insert(0, str(HERE / "shared"))
        from deep_crawl import own
        rows = con.execute("""select c.id, c.domain from companies c join classification k on k.company_id = c.id
                where k.class in ('investor','incubator') and c.id not in (select company_id from deep_crawl)""").fetchall()
        for cid, dom in rows:
            dom = re.sub(r"^www\.", "", (dom or "").lower())
            if dom and not any(own(e, dom) for (e,) in
                               con.execute("select lower(email) from emails where company_id = ?", (cid,))):
                return False
        return True
    except Exception:
        return False                 # unsure (old DB without a table): run the country as before


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    todo = args or list(COUNTRIES)
    if "--status" in sys.argv:
        for f in COUNTRIES:
            print(f"{f:22s} {status(f)}")
        return 0
    for folder in todo:
        if folder not in COUNTRIES:
            print("unknown country folder:", folder); continue
        if "--redo-finished" not in sys.argv and finished(folder):
            print(f"===== {folder}: already finished, skipped ({status(folder)})", flush=True)
            continue
        d = prepare(folder)
        print(f"\n===== {folder}: {len(COUNTRIES[folder][2])} cities x 8 investor types =====", flush=True)
        rc = subprocess.call([PY, "-u", "scrape.py"], cwd=d)
        db = d / "data" / f"investors_{folder.lower()}.db"
        if db.exists():
            subprocess.call([CLASSIFY_PY, "-u", str(HERE / "shared" / "classify_investors.py"), str(db)])
            # second pass on this country's investors: their own contact / team pages (2026-12-13)
            subprocess.call([PY, "-u", str(HERE / "shared" / "deep_crawl.py"), folder])
            subprocess.call([CLASSIFY_PY, "-u", str(HERE / "shared" / "build_outreach_list.py")])   # list stays current
        print(f"===== {folder} done (exit {rc}): {status(folder)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
