# Claudes scrape map (for agents)

Index of **scraping** projects under Claudes. Each major folder has a `README.md` with entry commands and DB paths. Campaign **send** scripts live under `elasticmail/<Country>/` and are not scrapers — they read these DBs.

Run **one search-heavy scrape at a time** when they share `Jobs/multi_search.py` engines (Seznam / Brave / Mojeek / Bing / Yandex).

## Shared search

| Path | Role |
|------|------|
| `Jobs/multi_search.py` | Multi-engine SERP (used by college finders + europe_company_scrape) |
| `Jobs/email_notify.py` | Progress / finish emails for long scrapes |
| `Jobs/govdata_enrich_engine.py` | Website + email enrich for `GovData_*` |
| `elasticmail/europe_company_scrape/shared/` | Company scrape engine + email crawl |
| `elasticmail/do_not_email.py` | Responder / college block lists (`shared_do_not_email.db`) |

## Company / employer scrapes

| Folder | What it finds | Main DB | README |
|--------|---------------|---------|--------|
| `elasticmail/europe_company_scrape/` | City×industry or list scrapes → company sites + emails | `<Country>/data/companies_*.db` | yes |
| `elasticmail/europe_company_scrape/India/` | India employers for Internsafar (not NASSCOM) | `India/data/companies_india.db` | yes |
| `elasticmail/europe_company_scrape/India_Recruiters/` | India recruiters / agencies | `India_Recruiters/data/recruiters_india.db` | yes |
| `elasticmail/europe_company_scrape/Gulf_Recruiters/` | Gulf recruiters | `Gulf_Recruiters/data/recruiters_gulf.db` | yes |
| `CRM/Companies/India/NasscomScraper/` | NASSCOM member companies | `CRM/databases/companies/india/nasscom_companies.db` | yes |
| `CRM/Companies/India/wellfound/` | Wellfound startups | `CRM/databases/companies/india/wellfound.db` | yes |
| `CRM/Companies/Bangladesh/` | BD companies | `CRM/databases/companies/bangladesh/` | yes |
| `CRM/Companies/Pakistan/` | PK companies | `CRM/databases/companies/pakistan/` | yes |

Planned (not built): India investors — see `India_investor_scrape_writeup.txt` (separate DB, never wire to colleges/employers).

## India college enrichment

Canonical college list: `CRM/databases/colleges/india/faculty_emails.db` (AISHE import).

| Folder | What it finds | Main DB / table | README |
|--------|---------------|-----------------|--------|
| `SmallNotFrequent/Scrape_aishe/` | College inventory from AISHE | `aishe_colleges.db` | yes |
| `CRM/Colleges/India/FacultyScraper/` | Faculty emails, IG, FB, degrees | `faculty_emails.db` | yes |
| `CollegeFacebookPages/` | Facebook pages | `data/college_facebook_pages.db` | yes |
| `CollegePhoneNumbers/` | Phone numbers | `data/college_phones.db` | yes |
| `CollegeXHandles/` | X / Twitter handles | `data/college_x_handles.db` | yes |
| `TPO/` | Legacy TPO/placement contacts (small) | `tpo_results.db` | yes |

Other college country inventories: `CRM/Colleges/{Nepal,Sri_Lanka,Pakistan,...}/` — see `CRM/Colleges/README.md`.

## Government / jobs scrapes

| Folder | What it finds | README |
|--------|---------------|--------|
| `IASGovt/` | India.gov / iGoD / MP-MLA contacts | yes |
| `GovtEduSkillHandles/` | Govt education/skill org X handles | yes |
| `Jobs/` (+ `GovData_*/`) | Shared search + sponsor/LMIA/H1B populate+enrich | yes |
| `Jobs/CVL-ScraperLinkedIn_SendMails/` | LinkedIn CV scrape + send | yes |
| `Jobs/StaffingUSA/` | US staffing firms | yes |
| `investment/` | Immigration / partnership scrapes | yes |

## After scrape → send

| Audience | Sender folder | Reads |
|----------|---------------|-------|
| India employers (Internsafar) | `elasticmail/India/employers/` | Naukri + Companies + NASSCOM + `companies_india.db` |
| India colleges | `elasticmail/India/colleges/` | `faculty_emails.db` |
| Country GCC employers | `elasticmail/<Country>/` | that country’s `companies_*.db` |
