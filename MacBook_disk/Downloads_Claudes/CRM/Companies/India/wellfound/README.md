# Wellfound (AngelList) India startups

Playwright scrape of Wellfound company profiles, then website email extraction. Label this as **startups** (with NASSCOM); do not call the city×industry India employer scrape a “startup list.”

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/wellfound

# Prefer profile mode (fresh Chrome profile every N companies + break)
python scrape_wellfound.py --mode profile

# After companies exist: crawl websites for emails
python extract_wellfound_emails.py
python export_csv.py
```

Uses local `venv/` with Playwright. Do not open DevTools while scraping. See docstring at top of `scrape_wellfound.py` for CDP / break options.

## DB

`CRM/databases/companies/india/wellfound.db` — tables `companies`, `emails`.

## Consumed by

`elasticmail/India/employers/` Hire Interns sources.
