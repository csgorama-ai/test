# Inbox Hiring Emailer (PublicLI_68): apply to LinkedIn hiring posts by email
Reads the "Jobs" emails in the `jainsandeep729` Gmail inbox. Each one holds a link to a LinkedIn hiring post. The script
opens the post logged out (Edge InPrivate, port 9342, never signed in to LinkedIn), reads the post text, decides if the job
fits, and emails the CV to the address in the post. LibreOffice makes the CV PDF.
Last updated: 2026-12-14.
## What it does
| Step | What |
|---|---|
| 1. Read the inbox | IMAP to Gmail, from the read watermark in `data/inbox_mail_read.db` (first run: `lookback_days` = 14). Keeps mail whose subject is "Jobs" (any capitals) or blank (`config/inbox_hiring_settings.json`). Days already read are not fetched again. |
| 2. Collect links | `extract_linkedin_links()`: post links (`/posts/`, `/feed/update/`, `urn:li:activity`, `lnkd.in/`). Images, scripts and other non-post links are skipped. Posts already handled are skipped. |
| 3. Open each post | `public_linkedin_browser.py` starts Edge InPrivate with an empty profile (`public_linkedin_edge_user_data/`), blocks X / Twitter links, closes sign-in pop-ups, strips the auth wall and saves the post text to `temp/inbox_posts_latest.json`. LinkedIn is closed before step 4. |
| 4. Judge and email | Offline: AI judges the post and the CV is tailored; a cold email with the CV attached goes out by Gmail (Brevo for posts with several addresses). The CV `.docx` is converted to PDF by headless LibreOffice (`/Applications/LibreOffice.app`). |
| 5. Pace | 6-15 s between page loads, 60-150 s between sent emails (human speed). `max_applications_per_run` = 0 (no cap). |
LinkedIn Easy Apply needs a logged-in session and is switched off in this copy.
The mail logic, database, AI prompts and CV tailoring come from `Claudes/_archived_hiring_emailers/LinkedIn_Hiring_Post_Emailer/src`
(`Zhiring_*.py`). The live `LinkedIn_Hiring_Post_Emailer` folder is only a stub, so the archived copy is used.
## Files
| Path | What |
|---|---|
| `src/Zinbox_hiring_suite.py` | the main script |
| `src/inbox_read_state.py` | read watermark (`data/inbox_mail_read.db`) |
| `src/public_linkedin_browser.py` | logged-out Edge InPrivate (or Firefox private) browser and the post scraper |
| `config/inbox_hiring_settings.json` | subject filter, blank subjects, `max_applications_per_run`, `lookback_days` |
| `config/public_linkedin_browser.json` | browser choice (Edge), port 9342, profile folders |
| `data/inbox_mail_read.db` | which mail dates have been read |
| `logs_and_reports/inbox_hiring_<date>_<time>.log` | one log per run (hand test runs of 2026-12-11) |
| `temp/` | extracted post text, Edge scratch files |
| `public_linkedin_edge_user_data/` | the Edge profile for logged-out opens (browser profile: not opened or listed) |
| `bin/*.bat` | Windows launchers for the three variants (Edge InPrivate 68, Firefox 35, Chrome Profile 2 67); not used on the Mac |
| `AGENTS.md` | rule: validate every code change (inspect, test, lint, fix) before calling it done |
| `/Volumes/Seagate/Launchers/scheduled_inbox_hiring.sh` | scheduled run; log `Launchers/logs/scheduled_inbox_hiring.log` |
| `~/Downloads/Claudes/helper_scripts/inbox_hiring_scheduled_daily1630.command` | opened by launchd in Terminal; closes its own window |
| `~/Library/LaunchAgents/com.sandeep.inbox.hiring.daily1630.plist` | schedule: 21:15 |
## Usage
```
cd /Volumes/Seagate/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68/src
python3 Zinbox_hiring_suite.py --self-test    # subject and link rules, no network
python3 Zinbox_hiring_suite.py --list-inbox   # print matching LinkedIn links in the lookback window only
python3 Zinbox_hiring_suite.py --check-imap   # verify the Gmail login only
python3 Zinbox_hiring_suite.py --dry-run      # open posts, send nothing, record nothing
python3 Zinbox_hiring_suite.py                # real run: sends application emails
```
`--list-inbox`, `--check-imap` and `--dry-run` log in to Gmail; `--dry-run` also opens LinkedIn posts. Run them at human speed and rarely.
## Schedule
21:15 daily (IST) through `scheduled_inbox_hiring.sh`. It waits up to 180 min for every other automation (Instagram, LinkedIn,
Naukri, Workday, ADP, Breezy, guest-form ATS, job portals, the email check) and stops the run after 60 min.
It then closes the Edge scrape window. Skipped the day the Karwaan Instagram campaign runs.
## History
- 2026-12-11: PublicLI_68 copy made for the Mac: logged-out Edge InPrivate (port 9342) instead of Chrome Profile 2;
  test runs the same evening (`logs_and_reports`). X / Twitter links blocked in the browser.
- 2026-12-11 23:49: scheduled daily at 21:15 with the busy check and 60-min hard stop. The 12-12 run did not start (Karwaan campaign).
- 2026-12-13: the 21:15 run was skipped after waiting 180 min for a Breezy run.
## Open
- No scheduled run has finished yet; the Workday / ADP / Breezy runs fill the afternoon and evening. Consider an earlier time or a longer wait.
- The 4 hand-test logs (2026-12-11) show only the Edge InPrivate post open; none shows a sent application. Sending the CV PDF from the Mac is not confirmed end to end.
- The script depends on the archived `_archived_hiring_emailers` folder; if it is moved, the import fails at start.

- 2026-12-14: Inbox Hiring Emailer moved from 16:30 to 21:15 (it waited 180 min behind Workday / ADP / Breezy and was
  skipped every day). Job portals: 30 min (NaukriGulf 10, Bayt 8, Hiredly 8).
