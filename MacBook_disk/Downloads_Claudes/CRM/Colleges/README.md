# College CRM scrapes

Canonical India college inventory lives in FacultyScraper’s DB (AISHE import). Country folders hold enrich scripts for non-India inventories.

## India (primary)

| Path | Role |
|------|------|
| `India/FacultyScraper/` | Faculty emails + IG/FB/degrees (+ student-body WIP). See that folder’s README. |
| DB | `CRM/databases/colleges/india/faculty_emails.db` |

Upstream inventory: `SmallNotFrequent/Scrape_aishe/` → `aishe_colleges.db`.

Sibling Claudes folders (read colleges from faculty DB, write own DBs):

- `CollegeFacebookPages/`, `CollegePhoneNumbers/`, `CollegeXHandles/`

## Other countries

`Bangladesh/`, `Nepal/`, `Sri_Lanka/`, `Pakistan/`, `Indonesia/` — mostly `enrich_emails_*.py` (website email crawl for that country’s college list).

Shared crawl helpers: `shared_utils/scraper_core.py`.

Send: `elasticmail/<Country>/colleges/`.
