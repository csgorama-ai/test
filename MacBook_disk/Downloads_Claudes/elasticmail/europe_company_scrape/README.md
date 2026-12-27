# Europe company scrape (shared engine)

Scraping only. GCC / hire-intern **send** scripts live under `elasticmail/<Country>/` (and India employers under `elasticmail/India/employers/`).

## What it does

Discovers companies (city × industry search, and/or curated “list of …” queries), finds websites, crawls for contact emails. Uses `Jobs/multi_search.py` (default engines: Seznam, Brave, Mojeek — not Google).

## Layout

```
europe_company_scrape/
  shared/           # scrape_engine.py, email_crawl.py, db.py
  run_startup_lists.py
  run_remaining_countries.py
  run_rescrape_countries.py
  <Country>/        # config.json, cities.json, scrape.py, data/companies_*.db
  India/            # India Employers for Internsafar (see India/README.md)
  India_Recruiters/
  Gulf_Recruiters/
```

## How to run

- One country: `cd <Country> && python scrape.py --workers 2` (or `Run_Scrape_*.command` with caffeinate).
- List-style startup/employer lists: `python run_startup_lists.py --countries India`
- Resume-safe: queries and name lookups are queued in SQLite; re-run continues.

See also `PURPOSE.txt` and `HOW_TO_RUN.txt`.

## Do not confuse

| This folder | Not this |
|-------------|----------|
| Company discovery scrape | `elasticmail/<Country>/send_emails.py` (send only) |
| India `companies_india.db` | NASSCOM / Wellfound (CRM Companies scrapers) |
| City×industry `scrape.py` | List run via `run_startup_lists.py` (same DB, different query kind) |
