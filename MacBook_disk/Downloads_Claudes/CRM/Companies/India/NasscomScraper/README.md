# NASSCOM member companies scraper

Scrapes the NASSCOM members listing, then crawls company websites for emails. This is a **startup/member portal** list — not the Internsafar city×industry employer scrape (`europe_company_scrape/India/`).

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/NasscomScraper

# 1) Collect members (Selenium, headed Chrome)
python scrape_nasscom.py

# 2) Crawl sites for emails
python scrape_company_emails.py
python scrape_company_emails.py --status
```

Also: `playwright_scraper.py` (Playwright alternative), `tools/import_from_sources.py`.

## DB

`CRM/databases/companies/india/nasscom_companies.db` (via `project_paths.DEFAULT_DB`)

## Consumed by

`elasticmail/India/employers/` (Hire Interns mailer sources include NASSCOM).

## Do not confuse

| This | Not this |
|------|----------|
| NASSCOM members | `europe_company_scrape/India/` (India Employers for Internsafar) |
| Wellfound startups | `CRM/Companies/India/wellfound/` |
