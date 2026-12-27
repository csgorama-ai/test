# AISHE College Scraper & Email Outreach

**Agent note:** This folder owns the AISHE college *inventory*. Downstream faculty crawl is `CRM/Colleges/India/FacultyScraper/` → `CRM/databases/colleges/india/faculty_emails.db`. Prefer FacultyScraper + college mailers for person emails; AISHE send path here is the older generic-role pipeline.

Scrape college data from the AISHE Higher Education Institution Directory, generate role-based contact emails, validate them with Apify (via the local **zeroclone** project), and send outreach in batches through [Brevo](https://developers.brevo.com/docs/getting-started).

## Pipeline

```
scrape_aishe_colleges.py  →  populate_generic_emails.py  →  send_college_emails.py
        │                              │                            │
   aishe_colleges.db            college_generic_emails         validate (Apify)
   (colleges table)             (4 roles × domain)             send (Brevo API/SMTP)
```

## Setup

```powershell
pip install -r requirements.txt
python -m playwright install chromium
```

Copy the mail config template and fill in your keys:

```powershell
copy mail_config.example.json mail_config.json
```

`mail_config.json` is gitignored. Never commit API keys or SMTP passwords.

## 1. Scrape colleges

`scrape_aishe_colleges.py` loads the AISHE directory in a headless browser, captures the same JSON the site uses (`getCollegeList`), and stores institutions in SQLite.

Each run resumes from the last saved index. Re-runs do not reopen the browser unless the cache is missing or you pass `--refresh`.

**Default entry page:**  
https://dashboard.aishe.gov.in/hedirectory/#/hedirectory/collegeDetails/C/1

```powershell
# First run — opens browser once, saves cache, inserts batch into DB
python scrape_aishe_colleges.py

# Process more colleges
python scrape_aishe_colleges.py --max-rows 500 --batch 50

# Entire cached list
python scrape_aishe_colleges.py --max-rows 0
```

| Option | Description |
|--------|-------------|
| `--batch N` | Colleges to process this run (default: 100) |
| `--max-rows N` | Stop after N list positions (default: 100; `0` = no limit) |
| `--refresh` | Re-download the list via browser |
| `--reset` | Delete the database and start from index 0 |
| `--db PATH` | SQLite file path (default: `aishe_colleges.db`) |

**Why Playwright?** The AISHE API uses client-side encrypted query parameters. Using a real browser avoids reimplementing that encryption.

**Output files:**
- `aishe_colleges.db` — SQLite database
- `aishe_college_list.cache.json` — full API list (avoids repeated browser runs)

## 2. Populate generic emails

`populate_generic_emails.py` creates four role-based addresses per college from each `web_url` domain:

- `placement@domain`
- `tpo@domain`
- `registrar@domain`
- `vc@domain`
- `director@domain`
- `principal@domain`
- `admin@domain`
- `info@domain`

```powershell
python populate_generic_emails.py
python populate_generic_emails.py --limit 100
python populate_generic_emails.py --rebuild
```

## 3. Validate and send emails

`send_college_emails.py` has two separate phases:

1. **Send** — up to `emails_per_run` from the validated backlog (FIFO). No Apify if the queue is empty.
2. **Validate** — up to `validation_per_run` new emails via Apify, stored for **future** runs.

Open a terminal in this folder, then:

```powershell
cd /Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/Scrape_aishe
```

### Python commands

| Command | What it does |
|---------|----------------|
| `python send_college_emails.py --list` | Show stats, daily quota, **recently sent emails** |
| `python send_college_emails.py --send-only` | **Send only** — FIFO from validated backlog (no Apify) |
| `python send_college_emails.py --validate-only` | **Validate only** — Apify batch for future sends |
| `python send_college_emails.py` | **Normal run** — send, then validate |
| `python send_college_emails.py --dry-run` | Preview both phases (no Apify, no Brevo) |
| `python send_college_emails.py --test-send sandeepjain200019@gmail.com` | Test local template to one inbox |
| `python send_college_emails.py --audit-brevo` | Check Brevo logs; mark `delivery_failed` and allow retry |
| `python send_college_emails.py --help` | Full command list |

**Typical daily manual run:**

```powershell
python send_college_emails.py
```

**Or use the batch file (same as above, with logging):**

```powershell
run_daily_send.bat
```

```powershell
# View database stats and sample emails
python send_college_emails.py --list

# List Brevo transactional template IDs
python send_college_emails.py --list-templates

# Preview queues without sending or validating
python send_college_emails.py --dry-run

# Send only (when backlog has validated emails)
python send_college_emails.py --send-only

# Validate only (build queue for tomorrow)
python send_college_emails.py --validate-only

# Normal: send from backlog, then validate new emails
python send_college_emails.py

# Test send to one address — skips Apify validation and DB
python send_college_emails.py --test-send sandeepjain200019@gmail.com
```

This does **not** validate via Apify, does **not** update the database, and does **not** count toward the daily send limit. Use it to preview your Brevo template in your inbox.

Each run sends up to **50** validated emails per run (fewer if the backlog is smaller), and validates up to **300** new emails via Apify. Daily cap defaults to 150 (`daily_send_limit`). Re-run to continue through the queue.

### Pipeline limits (`config/pipeline_config.json`)

Send/validate caps and timing live here (not in `mail_config.json`):

| Key | Description |
|-----|-------------|
| `emails_per_run` | Max emails to **send** per run (default: **50**; sends all available if fewer) |
| `validation_per_run` | Max emails to **validate** per run (default: **300**; `0` = skip) |
| `email_send_delay` | Seconds between successful sends (default: 10) |
| `daily_send_limit` | Max emails sent per calendar day (default: 150; `0` = no limit) |
| `daily_limit_timezone` | Timezone for the daily cap (`local` or e.g. `Asia/Kolkata`) |
| `validation_batch_size` | Apify batch size (default: 200) |

Point `mail_config.json` at this file:

```json
"pipeline_config_file": "config/pipeline_config.json"
```

### Mail config (`mail_config.json`)

| Key | Description |
|-----|-------------|
| `pipeline_config_file` | Path to pipeline limits JSON (default: `config/pipeline_config.json`) |
| `database` | Path to SQLite file |
| `zeroclone_dir` | Path to zeroclone project (Apify validation) |
| `apify_provider_config` | Path to zeroclone `provider_config.json` |
| `send_method` | `"api"` or `"smtp"` |

**Email template (local)** — edit files under `templates/`:

```json
"brevo": {
  "api_key": "xkeysib-...",
  "template_text": "templates/placementshub.txt",
  "template_html": "templates/placementshub.html",
  "sender": {
    "name": "Sandeep Jain",
    "email": "sender@yourcompany.com"
  },
  "subject": "Introducing PlacementsHub - A Unified Platform for Campus Placements"
}
```

- **Plain text:** `templates/placementshub.txt`
- **HTML:** `templates/placementshub.html`
- Edit these files to change the email body; no Brevo dashboard template needed.
- Optional legacy: set `template_id` to use a Brevo dashboard template instead (only if local files are removed).

**SMTP alternative** — set `"send_method": "smtp"` and fill the `smtp` block. Uses the same local template files.

## Database

### `colleges`

| Column | Description |
|--------|-------------|
| `aishe_code` | Primary key |
| `name`, `state`, `district` | Institution details |
| `web_url` | College website (used for email domains) |
| `year_of_establishment`, `location` | |
| `college_type`, `management` | |
| `affiliated_institution_type` | e.g. Affiliated College |
| `university_name`, `affiliated_university_id`, `university_type` | |
| `scraped_at` | |

### `college_generic_emails`

| Column | Description |
|--------|-------------|
| `email` | Full address (unique) |
| `aishe_code`, `role`, `domain` | Source college and role |
| `validation_result` | Apify result (e.g. `ok`, `invalid`) |
| `validated_at` | When validated |
| `is_sent` | `0` or `1` (API failures stay `0` so FIFO retries) |
| `sent_at` | When Brevo accepted the send |
| `delivery_result` | `accepted`, `delivered`, `api_failed`, `delivery_failed`, `success` (legacy), `bounce` |
| `message_id` | Brevo messageId for delivery audit |
| `send_error` | API or Brevo delivery error text |

**Send vs delivery:** Brevo may return `messageId` when the API **accepts** a send, then reject delivery later (invalid sender, etc.). The script records `delivery_result='accepted'` on API success and `api_failed` on immediate errors. Run `--audit-brevo` to reconcile with Brevo Transactional logs and mark `delivery_failed` rows for retry.

**Example queries (Python):**

```python
import sqlite3
conn = sqlite3.connect("aishe_colleges.db")
conn.execute("SELECT aishe_code, name, state FROM colleges LIMIT 10").fetchall()
conn.execute(
    "SELECT email, validation_result, is_sent FROM college_generic_emails LIMIT 10"
).fetchall()
```

## Project files

| File | Purpose |
|------|---------|
| `scrape_aishe_colleges.py` | Scrape AISHE college directory |
| `populate_generic_emails.py` | Build role-based emails from domains |
| `college_emails.py` | Email table schema and helpers |
| `send_college_emails.py` | Validate (Apify) and send (Brevo) |
| `templates/placementshub.txt` | Plain-text outreach email |
| `templates/placementshub.html` | HTML outreach email |
| `run_daily_send.bat` | Manual daily runner — double-click (calls `run_daily_send.ps1`, logs to `logs/`) |
| `run_daily_send.ps1` | PowerShell helper used by the batch file for live output |
| `mail_config.example.json` | Mail config template |
| `mail_config.json` | Your local config (gitignored) |
| `aishe_colleges.db` | SQLite database |
| `aishe_college_list.cache.json` | Cached college list |
| `requirements.txt` | Python dependencies |

## Dependencies

- **playwright** — browser scraping
- **sib-api-v3-sdk** — Brevo transactional email API
- **apify-client** — email validation (via zeroclone)

## Legacy

If you used the older CSV workflow, the scraper migrates `next_index` from `aishe_scrape.state.json` or row count from `aishe_colleges.csv` on the first database run.
