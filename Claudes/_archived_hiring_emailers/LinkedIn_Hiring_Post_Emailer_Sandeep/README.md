# LinkedIn Hiring Post Emailer — Sandeep's Account

A copy of `LinkedIn_Hiring_Post_Emailer`, adapted for Sandeep's second LinkedIn
account (`sandeep-jain-92b893259`) with a **send-and-rest** loop that closes
Firefox after every N emails sent and pauses before reopening — reducing
continuous LinkedIn uptime to avoid rate-limiting.

---

## How to Run

```
E:\Claudes\LinkedIn_Hiring_Post_Emailer_Sandeep\bin\LinkedIn_Hiring_PostEmailer_Sandeep_SecondaryAccount_ChromeProfile2_34.bat
```

**Options** (pass after the `.bat` name):

| Flag | What it does |
|---|---|
| *(none)* | Normal cycle — scans profiles, sends up to 3 emails |
| `--dry-run` | Full run but no email sent, nothing written to DB |
| `--test-email` | Sends a sample AI-drafted application to `test_recipient` (no browser) |
| `--test-post URL` | Evaluates one real post URL; email goes to `test_recipient` |
| `--check-smtp` | Verifies the Gmail app password only |

## Browser

Uses **Google Chrome, Profile 2** (`sandeepjain200019@gmail.com`) via remote debugging on port 9333 — NOT Firefox. This keeps Sandeep's secondary LinkedIn session completely separate from the primary account.

- Profile directory: `Profile 2` in `C:\Users\HP\AppData\Local\Google\Chrome\User Data`
- Debug port: `9333`
- Browser helpers: `src/chrome_utils.py` (unique to this project — do not copy from original)

**First run:** Chrome will open to LinkedIn with Profile 2. If not already logged in, log in manually. The session is saved in the Chrome profile for all future runs.


---

## Project Structure

```
LinkedIn_Hiring_Post_Emailer_Sandeep/
│
├── bin/
│   └── hiring_email_suite_sandeep.bat   ← launcher (run this)
│
├── config/
│   ├── hiring_email_settings.json       ← main settings (cycle limits, rest, sender)
│   ├── hiring_sources.json              ← LinkedIn profiles to scan for hiring posts
│   ├── hiring_search.json               ← keyword search settings
│   └── hiring_search_terms.json         ← search terms for the keyword search
│
├── data/
│   └── hiring_post_emails.db            ← SQLite DB (applied jobs, processed posts)
│
├── logs_and_reports/
│   └── hiring_emailer_YYYYMMDD_HHmmss.log
│
└── src/
    ├── Zhiring_suite.py     ← UNIQUE TO THIS PROJECT — send-and-rest cycle logic
    ├── chrome_utils.py      ← UNIQUE TO THIS PROJECT — Chrome Profile 2 browser helpers
    ├── Zhiring_config.py    ← paths, settings, JS constants (shared, copied)
    ├── Zhiring_db.py        ← SQLite helpers (shared, copied)
    ├── Zhiring_prompts.py   ← AI calls: judge post, compose email (shared, copied)
    ├── Zhiring_tasks.py     ← browser tasks: collect posts, process post (shared, copied)
    ├── Zhiring_utils.py     ← Firefox/Selenium, email sending, helpers (shared, copied)
    └── Zhiring_search_suite.py  ← keyword search runner (shared, copied)
```

> **Shared files** (`Zhiring_config.py` through `Zhiring_search_suite.py`) are
> identical copies from `LinkedIn_Hiring_Post_Emailer`. If the original is
> updated, copy the changed files here too.  
> **`Zhiring_suite.py` is the only file unique to this project** — it contains
> the send-and-rest loop. Do not overwrite it from the original.

---

## Key Settings (`config/hiring_email_settings.json`)

| Setting | Current value | What it does |
|---|---|---|
| `sender_email` | `jainsandeep729@gmail.com` | Gmail address emails are sent FROM |
| `email_config_path` | `email_config729.json` | File holding the Gmail app password |
| `cv_path` | `Profile Sandeep Sep26.docx` | CV attached to every application |
| `max_applications_per_cycle` | **3** | Stop after this many emails sent per run |
| `rest_after_every_n_emails` | **1** | Close Firefox and pause after every N sent emails. Change to `2` to pause after every 2 emails |
| `rest_between_batches_seconds` | **300** | Seconds Firefox stays closed during each pause (300 = 5 minutes) |
| `same_email_cooldown_days` | `2` | Won't email the same address again within this many days |
| `dry_run` | `false` | Set to `true` to test without sending |

---

## Send-and-Rest Loop (the key difference from the original)

The original project uses one continuous Firefox session for the whole cycle.
This project closes Firefox and pauses **after every N sent emails** to reduce
continuous LinkedIn uptime.

**Current behaviour** (`rest_after_every_n_emails: 1`):
```
Open Firefox → scan profiles, open posts
  Email 1 sent → close Firefox → 5 min pause → reopen Firefox → continue
  Email 2 sent → close Firefox → 5 min pause → reopen Firefox → continue
  Email 3 sent → close Firefox → cycle complete → summary email sent
```

**To pause after every 2 emails instead**, change one line in
`config/hiring_email_settings.json`:
```json
"rest_after_every_n_emails": 2
```

**To increase the cycle limit** (e.g. send 5 emails per run):
```json
"max_applications_per_cycle": 5
```

**To change the pause duration** (e.g. 10 minutes):
```json
"rest_between_batches_seconds": 600
```

---

## LinkedIn Profile Sources (`config/hiring_sources.json`)

Contains the list of LinkedIn profiles whose recent posts are scanned for
hiring posts with an email address. Starts with the same 75 profiles as the
original project.

- Set `"enabled": false` on any profile to stop scanning it.
- `"auto_add_profiles": true` — when an application is sent, the post author's
  profile is automatically appended for future cycles.
- `"shuffle_profiles": true` — profiles are visited in random order each cycle.

To add a profile manually:
```json
{
  "name": "Person Name",
  "url": "https://www.linkedin.com/in/their-slug/",
  "enabled": true
}
```

---

## Database (`data/hiring_post_emails.db`)

SQLite database — separate from the original project's DB. Tables:

| Table | What it stores |
|---|---|
| `applied_jobs` | Every email sent: post URL, job title, company, email address, subject, body, CV path, timestamp |
| `processed_posts` | Every post evaluated but not applied to: URL, status, reason |
| `post_links` | Maps short links (lnkd.in) to their resolved activity IDs |
| `scanned_job_emails` | Every email address seen in a post, even if not applied to |
| `run_state` | Key/value store for run state persistence |

---

## AI Keys

- **Primary**: DeepSeek (`E:\Claudes\keysai\deepseek_key.json`) — judges posts and drafts emails
- **Fallback**: NVIDIA NIM key pool (`E:\Claudes\nvidia keys2\`) — used when DeepSeek fails

---

## Emails

- **Applications sent from**: `jainsandeep729@gmail.com` (app password in `email_config729.json`)
- **Summary report sent to**: `jainsandeep729@gmail.com` at end of every cycle
- **LinkedIn account scanned**: `sandeep-jain-92b893259` (Firefox profile)
