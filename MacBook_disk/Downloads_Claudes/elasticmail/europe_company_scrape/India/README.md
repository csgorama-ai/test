# India Employers for Internsafar / PlacementHub

Scrape Indian employers into `data/companies_india.db`. Read by the Hire Interns mailer (`elasticmail/India/employers/`, source label **India Employers for Internsafar**).

**Not** the NASSCOM or Wellfound lists (those live under `CRM/Companies/India/`).

## Two phone-related scripts

### Part 1 — NEW employers + phones
Search → new company websites → emails **and** phones in one pass.

```bash
cd /Users/sandeepjain/Downloads/Claudes/elasticmail/europe_company_scrape/India
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u scrape_new_with_phones.py --workers 1
# or: ./Run_Scrape_India_New_With_Phones.command
```

### Part 2 — Phones for EXISTING employers
Backfill phones for companies already in the DB (no new search).

```bash
cd /Users/sandeepjain/Downloads/Claudes/elasticmail/europe_company_scrape/India
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u scrape_phones.py --workers 1
# or: ./Run_Scrape_India_Employer_Phones.command

python -u scrape_phones.py --status
python -u scrape_phones.py --export data/india_employer_phones.csv
```

Do **not** run Part 1 and Part 2 at the same time on the same DB/IP.

## Other entry points

```bash
# City × industry grid only (emails, no phones) — original pass, largely finished
cd /Users/sandeepjain/Downloads/Claudes/elasticmail/europe_company_scrape
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u India/scrape.py --workers 1

# Older list-query pass (list kind; already largely finished)
python -u run_startup_lists.py --countries India
```

## DB

- Path: `India/data/companies_india.db`
- Tables: `companies`, `emails`, `search_queries` (`kind` = `list` or `search`), `list_names`,
  `phone_scrape_queue`, `company_phones`
- Finished queries stay finished; Part 1 seeds new startup/SME-style queries via `config_new_with_phones.json`.
- Phone scrape is resume-safe.

## Config

- `config.json` — original city × industry email scrape
- `config_new_with_phones.json` — Part 1 (startup/SME queries + `collect_phones`)
- `config_phones.json` — Part 2 pacing / workers

## Notes for agents

- Do not call this a “startup list”; “startup” is reserved for NASSCOM/Wellfound-style portals.
- `skip_known_domains: true` avoids re-crawling sites already in the DB.
- Send: `elasticmail/India/employers/send_emails.py --campaign campaign_3`
