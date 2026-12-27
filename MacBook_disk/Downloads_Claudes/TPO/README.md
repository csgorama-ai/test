# TPO / placement contact scrape (legacy)

Older Selenium-based scraper for Training & Placement / career-cell contacts. Small DB (~dozens of rows). Prefer enriching colleges via FacultyScraper / site crawl for production scale.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/TPO
python tpo_scraper.py
# Windows: run_tpo_scraper.bat
```

Keywords: `keywords.txt`. Results: `tpo_results.db`, `tpo_contacts.csv`.

Also: `linkedin_connect.py` (LinkedIn outreach helper — not a college inventory scrape).
