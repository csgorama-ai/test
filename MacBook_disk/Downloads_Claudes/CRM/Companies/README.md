# Company CRM scrapes (portal / country directories)

These are **named-list or directory** company scrapes. City×industry Europe/India employer discovery lives under `elasticmail/europe_company_scrape/` instead.

| Folder | What | DB |
|--------|------|-----|
| `India/NasscomScraper/` | NASSCOM members | `databases/companies/india/nasscom_companies.db` |
| `India/wellfound/` | Wellfound startups | `databases/companies/india/wellfound.db` |
| `Bangladesh/` | BD companies + startups | `databases/companies/bangladesh/` |
| `Pakistan/` | PK companies | `databases/companies/pakistan/` |

Shared DBs root: `CRM/databases/companies/`.

See each folder’s `README.md`. India Hire Interns mailer also reads `europe_company_scrape/India/data/companies_india.db` (not under this tree).
