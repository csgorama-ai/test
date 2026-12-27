College Faculty Email Scraper — batch helpers
=============================================

Each command has its own .bat (no multi-mode switcher required).

  batch\00_launch_faculty_scrape_menu.bat
  batch\import_colleges.bat
  batch\scrape_faculty_emails.bat
  batch\scrape_faculty_emails_loop.bat
  batch\scrape_faculty_emails_status.bat
  batch\scrape_faculty_emails_export.bat
  batch\scrape_faculty_emails_reset_failed.bat
  batch\scrape_faculty_emails_dry_run.bat

Shared:
  batch\_env.bat                 cd + ensure data/logs/output/config
  batch\check_scrape_remaining.py  used by the loop runner

Limits live in config\scrape_config.json
  (batch, dry_run_batch, delay_seconds, max_pages, state, aishe_db).
