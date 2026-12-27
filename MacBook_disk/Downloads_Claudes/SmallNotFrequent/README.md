# SmallNotFrequent (MacBook copy): old LinkedIn like/post scripts and the AISHE college scraper + mailer
Rarely used projects from the Windows era. This copy holds three real projects: `LinkedIn_Like/Working` (LinkedIn
suite: like, comment, congratulate, with several SQLite DBs), `LinkedIn_post/Working` (LinkedIn poster + posts DB) and
`Scrape_aishe` (scrapes the AISHE college directory into SQLite, builds role-based emails, validates them, sends
outreach through Brevo). `tweetsALL`, `tweetsALL - Copy` and `Instagram` here are empty skeletons.
**Which copy is live:** the Seagate copy `/Volumes/Seagate/Claudes/SmallNotFrequent` holds the real `tweetsALL`
(1.2 GB: code, `tweets.db`, logs) and `Instagram/Working` code. This MacBook copy is the live one only for
`LinkedIn_Like`, `LinkedIn_post` and `Scrape_aishe`. No overlap in content between the two disks.
Status: **by hand / parked**. Nothing in `~/Library/LaunchAgents`, `Launchers/*.sh` or `helper_scripts` references it.
Newest files: logs and DBs from Aug-Sep 2026 (Scrape_aishe send logs run to June 2026). Scheduling on Windows is
unclear (`Scrape_aishe/run_daily_send.bat` / `.ps1` suggest a Windows scheduled send).
| File / folder | What |
|---|---|
| `Scrape_aishe/README.md`, `readme.txt` | Full pipeline notes: scrape -> `populate_generic_emails.py` -> validate (Apify via zeroclone) -> `send_college_emails.py` (Brevo). Says the faculty crawl now lives in `CRM/Colleges/India/FacultyScraper/` |
| `Scrape_aishe/aishe_colleges.db`, `.csv`, `aishe_college_list.cache.json` | Scraped college inventory (78 MB folder) |
| `Scrape_aishe/mail_config.json` (also `mail_config..json`) | Brevo / SMTP keys: SECRET, not shown here. Template: `mail_config.example.json` |
| `Scrape_aishe/config/pipeline_config.json` | Pipeline settings (see `config/README.txt`) |
| `Scrape_aishe/templates/`, `logs/` | Email templates (placementshub) and send / validate logs |
| `LinkedIn_Like/Working/linkedin_suite.py` | Main LinkedIn suite; plus `linkedin_comment.py`, `linkedin_congratulate.py`, `claude_comment.py` |
| `LinkedIn_Like/Working/*.db` | `linkedin_likes`, `linkedin_ai_comments`, `linkedin_colleges`, `linkedin_connections`, `linkedin_jobs`, `congratulations` |
| `LinkedIn_post/Working/` | `linkedin_poster-AI-working.py`, `build_db.py`, `linkedin_posts.db` |
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
How to run: Windows `.bat` / `.ps1` (`Scrape_aishe/run_daily_send.bat`, `run_validate_all.bat`; setup
`pip install -r requirements.txt`, `python -m playwright install chromium`). On the Mac run the `.py` files directly
with `python3` after reading `Scrape_aishe/README.md`; not tested on the Mac. Do not send mail without checking the
do-not-email DBs in `elasticmail`. Unclear: whether `Scrape_aishe` sending is still wanted (superseded by `elasticmail`).
