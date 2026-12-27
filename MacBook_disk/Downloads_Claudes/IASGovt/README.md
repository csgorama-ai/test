# India.gov.in Contact Directory Scraper

**Agent note:** Government officer contacts (not colleges/employers). Related X-handle scrape: `GovtEduSkillHandles/`. Index: `Claudes/SCRAPE_MAP.md`.

Scrapes central government ministry and department officer contacts from the [India Portal Contact Directory](https://www.india.gov.in/directory/contact-directory).

Pattern matches `Scrape_aishe` and `investment`: SQLite storage, cached source list, resumable batch runs, and timestamped logs.

## Folder layout

```
IASGovt/
  scrape_india_govt_contacts.py   # scrape entry point
  send_govt_emails.py              # email send entry point
  project_paths.py                 # paths + import setup
  lib/                             # shared Python modules
  config/                          # all JSON settings (+ README.txt)
  batch/                           # 3 batch operations + menu
  templates/bodies/                # HTML email bodies
  templates/subjects/              # email subject lines
  data/                            # SQLite DB + cache (gitignored)
  logs/                            # run logs (gitignored)
  tests/
```

## What it collects

For each central ministry / department / independent department (103 organizations):

- Organization title, address, phone, fax, URL
- Officers: name, designation, section, phone, fax, address
- Emails normalized from obfuscated forms such as `user[at]nic[dot]in`, `user at nic dot in`, etc.

## Quick start

```bat
cd /Users/sandeepjain/Downloads/Claudes/IASGovt
copy config\scrape_config.example.json config\scrape_config.json
python scrape_india_govt_contacts.py
```

Or open the menu (3 operations):

```bat
batch\00_launch_india_govt_project_menu.bat
```

Or run individually from the `batch\` folder:

```bat
batch\scrape_india_govt_ministry_officer_contacts.bat
batch\scrape_india_govt_ministry_officer_contacts.bat loop
batch\scrape_india_govt_ministry_officer_contacts.bat status
batch\scrape_india_govt_ministry_officer_contacts.bat export
```

Each run processes 10 organizations by default, then saves the resume index. Run again to continue.

## Useful commands

```bat
python scrape_india_govt_contacts.py --status
python scrape_india_govt_contacts.py --batch 20
python scrape_india_govt_contacts.py --refresh
python scrape_india_govt_contacts.py --reset
python scrape_india_govt_contacts.py --export-csv data\officers.csv
```

## Resume checkpoint

- `data/central_orgs.cache.json` — organization list (refreshed with `--refresh`)
- `scrape_meta.next_org_index` in `data/india_govt_contacts.db` — where the last run stopped

## Output tables

- `organizations` — one row per ministry/department
- `officers` — one row per officer contact

Logs are written to `logs/scrape_YYYY-MM-DD_HH-MM-SS.log`.

## Email sending (Brevo)

Officer emails from the scrape DB are sent via Brevo, following the same pattern as `Scrape_aishe`.

```bat
pip install -r requirements.txt
copy config\mail_config.example.json config\mail_config.json
batch\send_govt_officer_outreach_emails_brevo.bat list
batch\send_govt_officer_outreach_emails_brevo.bat dry
batch\send_test_outreach_email_to_sandeepjain200019.bat
batch\send_govt_officer_outreach_emails_brevo.bat
```

Config files (all under `config/`):

| File | Purpose |
|------|---------|
| `config/mail_config.json` | Brevo API key, sender, template paths (gitignored) |
| `config/pipeline_config.json` | `emails_per_run`, `daily_send_limit`, `email_send_delay` |
| `config/scrape_config.json` | Scraper batch size and API delay |

Template: `templates/bodies/govt_seed_intro.html` with placeholders `{{SalutationOrSirMadam}}`, `{{DepartmentOrMinistry}}`.

Send tracking is stored in the `email_sent` table in the same SQLite database.

## Compliance

This scraper is designed for **public, official contact data** published by the Government of India for citizen and institutional communication.

### Data source

We use the same JSON API the India Portal calls in the browser (Network → Fetch/XHR), not rendered HTML or headless browsers:

| Purpose | Endpoint | Query type |
|---------|----------|------------|
| Organization list | `POST /directory/contact-directory/api` | `GetMinstriesAndDepartment` |
| Officer contacts | `POST /directory/contact-directory/api` | `Central_Contact_Directory_Filter_ById` |

Source page: [Contact Directory](https://www.india.gov.in/directory/contact-directory)

### robots.txt

Fetched from `https://www.india.gov.in/robots.txt`:

```
User-Agent: *
Allow: /*
Crawl-delay: 10
```

The default `delay_seconds` is **10** to match `Crawl-delay`. Do not lower it for bulk runs unless you have explicit permission. Paths under `/directory/` are allowed.

### Request volume (central scope)

| Item | Approximate count |
|------|-------------------|
| Ministries / departments / independent depts | 103 organizations |
| API calls for a full central run | ~104 (1 list + 1 detail per org) |
| Time at default delay | ~17 minutes for a full run |

State/UT and district directories are much larger and are **not** included in the current scraper.

### What we do

- No login or access-control bypass
- Resume checkpoints and cached org list to avoid redundant requests
- Configurable batch size (default 10 orgs per run)
- Retry with backoff on transient errors

### What you are responsible for

- **Terms of use** — confirm automated access is acceptable for your use case; contact the portal if unsure.
- **Anti-spam / privacy law** — official emails are not consent for marketing. Follow applicable rules (e.g. India DPDP, CAN-SPAM equivalents) and your outreach policies.
- **Intended use** — appropriate for public-directory lookups; not for harassment, spam, or resale of personal data.

To use a slower pace, edit `config/scrape_config.json`:

```json
"delay_seconds": 15.0
```
