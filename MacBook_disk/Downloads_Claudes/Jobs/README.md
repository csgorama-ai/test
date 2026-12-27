# Jobs (shared search + sponsor enrich + outreach scrapers)

## Shared modules (used by many Claudes scrapers)

| File | Role |
|------|------|
| `multi_search.py` | Multi-engine SERP (Seznam / Brave / Mojeek / Bing / Yandex). Run **one** search-heavy job at a time. |
| `email_notify.py` | Progress / finish emails for long scrapes |
| `govdata_enrich_engine.py` | Parallel website + contact-email enrich for `GovData_*` folders |

## GovData_* (visa / sponsor lists)

Each `GovData_<Country>_*/` folder:

1. **Populate** — import official sponsor / LMIA / H1B list into `data/*.db`
2. **Enrich** — `enrich_*.py` wraps `govdata_enrich_engine` (find website + crawl emails)
3. **Send** (some countries) — `send_*_emails.py` in the same folder, or `elasticmail/employers_sponsors/`

Examples: `GovData_UK_Sponsors/`, `GovData_Canada_LMIA/`, `GovData_US_H1B/`, `GovData_Netherlands_IND/`, …

## Other scrape pipelines here

| Folder | What |
|--------|------|
| `StaffingUSA/` | US staffing firms + CV outreach (see its README) |
| `CVL-ScraperLinkedIn_SendMails/` | LinkedIn company/employee scrape + validated send |

## Agent note

Sponsor enrich and college/employer `multi_search` jobs compete for the same search engines — serialize them.
