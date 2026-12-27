# ATS Job Apply (Sandeep)

Standalone project for **external ATS / company career-site applications**.

## Scope

- Target: Greenhouse first (Lever / Ashby / Workday later, one at a time)
- **Not** LinkedIn Easy Apply
- **Not** wired into `Firefox LinkedIn_JobsAutomation_Sandeep_79`

## Current status

Greenhouse end-to-end path is implemented. Other ATS types are intentionally not run until Greenhouse is done.

## Layout

```
config/                 # examples + local overrides (local gitignored)
src/main.py             # entry
src/ats/greenhouse.py   # Greenhouse guest apply
src/discover.py         # public board/API discovery (no LinkedIn scrape)
src/email_inbox.py      # Gmail IMAP verification codes
CV/                     # local resumes (gitignored)
data/                   # apply results (gitignored)
logs/                   # screenshots (gitignored)
```

## Setup

1. Copy `config/settings.example.json` → `config/settings.local.json`
2. Copy `config/applicant.example.json` → `config/applicant.local.json`
3. Point `email_config_path` at existing Claudes Gmail App Password JSON (never commit it)
4. Place a PDF resume under `CV/` (gitignored)

## Run — Greenhouse only

```bash
cd /Users/sandeepjain/Downloads/Claudes/ATS_JobApply_Sandeep
PY=/Users/sandeepjain/Downloads/Claudes/.venv/bin/python

# Fill form only (no submit)
$PY -u src/main.py --ats greenhouse --dry-run

# Real submit (requires settings.local.json live_apply or --live)
$PY -u src/main.py --ats greenhouse --live
```

## Secrets

Do not commit `.env`, `*.local.json`, credentials, browser profiles, or CVs. See `.gitignore`.
