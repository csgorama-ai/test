# LinkedIn leadership finder (USA / Europe employers)

For each company in `europe_company_scrape/<Country>/data/companies_*.db`, run:

```text
site:linkedin.com/in/ "Company Name" ("CEO" OR "Managing Director" OR "COO" OR "CTO" OR "VP" OR "Director" OR "Founder" OR "Head of")
```

Parse people from LinkedIn profile hits and fill **four email columns**:

| Column | Example |
|--------|---------|
| `email_firstname` | `sandeep@company.com` |
| `email_firstname_lastname` | `sandeep.jain@company.com` |
| `email_firstinitial_lastname` | `s.jain@company.com` |
| `email_firstnamelastname` | `sandeepjain@company.com` |

Does **not** verify or send. Output: `data/leadership.db`.

## Commands

```bash
cd /Users/sandeepjain/Downloads/Claudes/elasticmail/linkedin_leadership

# Browser: print queries (+ Google URLs) for the first 10 US companies
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py \
  --print-queries --country United_States --limit 10

# Optional: open those Google tabs
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py \
  --print-queries --open-browser --country United_States --limit 5

# Automated search → DB (resume-safe; default limit 4500 for Bright Data free tier)
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py \
  --country United_States --limit 4500

# Several countries
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py \
  --country Germany --country Netherlands --limit 100

# All configured countries
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py --all --limit 200

# Status / CSV
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py --status
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u find_leaders.py --export-csv data/leadership.csv --all
```

Title list and countries: `config.json`.

## Bright Data (free tier)

Default search backend is **Bright Data** (`cli_unlocker` zone).

- SERP engines (Google skipped): **Bing → Yandex → DuckDuckGo → Yahoo → Baidu → Naver**
- Soft cap **4500 API calls per key** (headroom under ~5000 free-tier)
- Key files (one line each, API key only):
  1. `brightdataapicsgorama.json` — current account
  2. `brightdata_api_key_2.json` — second Google account (add when ready)
- When key 1 hits 4500 (or quota error), the script **auto-switches** to key 2
- Usage tracked in `data/leadership.db` → `api_key_usage`

```bash
# After registering the second account, save its key:
# echo 'YOUR_SECOND_API_KEY' > brightdata_api_key_2.json
# chmod 600 brightdata_api_key_2.json
```

## Engine cooldown (ddgs fallback only)

If `brightdata.fallback_to_ddgs` is true, rotates bing/brave/duckduckgo/mojeek/yahoo with cooldowns. Default is Bright Data only.
