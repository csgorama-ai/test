# Staffing USA

CV outreach pipeline: scrape US staffing companies (Google + Dice), store contacts in SQLite, send emails via Brevo.

## Layout

```
StaffingUSA/
├── staffing/          # Python package (pipeline, scrapers, sender)
├── config/            # JSON settings (credentials gitignored)
├── templates/         # Email HTML templates
├── scripts/           # Windows batch launchers
├── data/              # SQLite DB + scrape state
├── logs/              # Run logs
└── archive/           # Legacy partnership-era code
```

## Quick start

1. Copy `config/mail_config.example.json` → `config/mail_config.json` and add Brevo keys.
2. Optionally copy `config/dice_credentials.example.json` → `config/dice_credentials.json` for Dice login.
3. Run `scripts\send_staffing_cv.bat` or:

```powershell
python -m staffing.staffing_pipeline status
python -m staffing.staffing_pipeline run --region "United States"
```

## CLI

| Command | Module |
|---------|--------|
| Full pipeline | `python -m staffing.staffing_pipeline run` |
| Dice only | `python -m staffing.dice_scraper` |
| DB cleanup | `python -m staffing.cleanup_staffing_db` |

Config: `config/sender_config.json`, `config/industries.json`, `templates/staffing_cv.html`.
