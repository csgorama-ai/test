# Bangladesh companies scrape

Directory / spider scrapes into CRM company DBs for Bangladesh employers.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CRM/Companies/Bangladesh
python init_db.py
python scrape_companies.py          # category directory scrape
python scrape_all_categories.py
python spider_bd.py                 # broader crawl
python enrich_websites_bd.py
python scrape_emails.py

# Startups (separate DB)
python StartupTalky/scrape_startuptalky.py
python enrich_startups_bd.py
```

## DBs

| DB | Path |
|----|------|
| Companies | `CRM/databases/companies/bangladesh/companies_bangladesh.db` |
| Startups | `CRM/databases/companies/bangladesh/startups_bangladesh.db` |

Send: `elasticmail/Bangladesh/employers/`.
