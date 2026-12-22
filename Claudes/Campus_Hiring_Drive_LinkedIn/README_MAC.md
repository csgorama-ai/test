# Campus Hiring Drive: migration to Mac

This project was built and tested on Windows. The port to Mac, including path changes, is done on the Mac itself. It will run there as a scheduled job.

## Goal on the Mac

1. Run the daily campus searches (8 Google queries) on a schedule.
2. Extract contacts to CSV.
3. **Share the CSV file on Telegram.**

## What is in the zip

| Folder / file | Contents |
| --- | --- |
| `04_Generate_Status_Report/` | HTML status report script |
| `07_Automated_Search_Launcher/` | Google search cards (`campus_queries.py`) and the search runner |
| `08_Move_Downloads_And_Extract_CSV/` | Moves saved pages, opens LinkedIn posts, extracts contacts to CSV |
| `09_Full_Automation/` | Unattended runner that chains 07, 08 and 04 |
| `shared/` | Common code (dates, database, Edge path) |
| `data/campus_hiring.db` | Which search days are already covered |
| `csv/`, `backup/` | Existing contact and post CSV files |
| `README.md` | Original Windows documentation |

Left out to keep the zip small: `processed/`, `saved_linkedin_posts/`, `saved_linkedin_profiles/`, `scraped_text/`, logs, `.git`, and the Edge profile. The empty folders are in the zip. Without the saved pages, posts that were already saved may be opened again.

## Search queries (8)

Defined in `07_Automated_Search_Launcher/campus_queries.py`. Each runs with `after:` and `before:` dates added.

1. `site:linkedin.com/posts/ "CAMPUS HIRING DRIVE"`
2. `site:linkedin.com/posts/ "Campus Placement Drive Opportunity"`
3. `site:linkedin.com/posts/ "Hiring Through Campus Placements"`
4. `site:linkedin.com/posts/ "Campus Hiring Drive 2026"`
5. `site:linkedin.com/posts/ "Campus Hiring Drive 2027"`
6. `site:linkedin.com/posts/ "Calling All TPOs"`
7. `site:linkedin.com/posts/ "CONNECTING WITH COLLEGES"`
8. `site:linkedin.com/posts/ "We're Hiring Through Campus Placements"`

## Porting notes for the Mac (to be done there)

Things in the code that are Windows-specific:

- `.bat` launchers: replace with shell commands or the scheduler entry.
- `shared/common.py`: `EDGE_PATH_CANDIDATES` (Windows Edge paths) and `LINKEDIN_PROJECT` (hardcoded `C:\Users\sandeep\...` path for the Edge profile and the SingleFile downloads folder).
- `09_Full_Automation/run_full_automation.py`: `ctypes.windll` (keep awake), `taskkill` (end hung steps).
- `09_Full_Automation/search_unattended.py`: PowerShell `Get-CimInstance` check for other running scripts.
- Edge profile is not in the zip: set up the browser, SingleFile extension, and the Google and LinkedIn logins again.

## Requirement: Google blocks must not stall the run

Google may show a soft block (unusual-traffic page, CAPTCHA, empty results) or a hard block. Google does not block every query. It typically blocks only one or two queries in a run.

Required behavior:

- When a query is blocked (soft or hard), **skip it and move on to the next query.** Do not wait for it to clear.
- A failed query is not a big deal. The run must still finish the remaining queries, then do extraction and the report.
- Never let one blocked query hang the whole script. Use a short fixed timeout per query, and at most one quick retry.
- If a few queries are skipped, that is fine. Log which queries were skipped and why, and keep going.
- Do not mark days as failed because of a skipped query. Days are still recorded as covered when the run finishes.
- Keep the pause between queries short. Avoid long rests after a block. If a fresh browser is needed, start one and continue with the next query.

Current Windows behavior for reference (`09_Full_Automation/search_unattended.py`): a blocked query is already dropped and the run goes on with the next one, but it first waits up to 2 minutes for a CAPTCHA and then rests 3 to 5 minutes (`CAPTCHA_WAIT`, `BLOCK_REST`). On the Mac, shorten or remove those waits to meet the requirement above.

## Scheduled job

The job runs unattended on the Mac, so every step must have a time limit and must not wait for a person. If a query or step fails, log it and continue. Logs go to the `logs/` folders.

## Last step: share the CSV on Telegram

After extraction, the CSV file must be shared on Telegram.

- File: the newest `csv/campus_contacts_HHMM.csv` (and `csv/campus_posts_HHMM.csv` if wanted).
- Telegram is set up on the Mac, so the sending is done there.
- If a bot is used, keep the bot token and chat ID in environment variables (for example `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`). Do not put them in code or in the zip.
- Send even if some queries were skipped because of blocks.

## DONE on the Mac (2026-12-21)
Project: `/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn`. Originals of every changed file: `*.windows_original`.

| Launcher (double-click) | Was | What it does |
|---|---|---|
| `RUN_1_Setup_Browser.command` | RUN_07A | One time: the project's own Edge (profile `~/Downloads/Claudes/Campus_Hiring_Drive/edge_profile`, port 9333). Add SingleFile, sign in to Google |
| `RUN_2_Test_One_Query.command` | RUN_09T | Full chain with one query ("Calling All TPOs"), days not recorded, CSV to Telegram |
| `RUN_3_Full_Automation.command` | RUN_09 | The daily run (also what the schedule starts) |

Changes:
- `shared/common.py`: Mac Edge path; the project has its OWN Edge profile (internal disk) and SingleFile folder
  (`07_Automated_Search_Launcher/downloads`) instead of the Windows LinkedIn project's.
- `run_full_automation.py`: `caffeinate` instead of `ctypes.windll`; hung steps ended with `pgrep -P` + kill instead
  of `taskkill`; new last step: newest `campus_contacts_HHMM.csv` (+ posts CSV) sent on Telegram as files, even
  if queries were skipped. The bot token is NOT in the code (Mac shared bot, `shared/ntfy_gate.py`).
- `search_unattended.py`: `pgrep` instead of PowerShell. **Google block (user rule, overrides 'skip and go on'):**
  the first block stops ALL Google searches for that run, no fresh browser, 45-min cool-down
  (`09_Full_Automation/google_block_until.txt`). Extraction, report and Telegram still run. Days are not recorded as
  covered when a block stopped the run, so the next run searches them again. CAPTCHA wait 20 s (was 120).
- `move_and_extract.py`: 6-15 s between LinkedIn page loads (was about 2 s) - user rule for LinkedIn.

### The file on Telegram (user 2026-12-21)
`csv/campus_contacts_cumulative.csv` (built by `09_Full_Automation/build_cumulative.py` after every run): ALL contacts
from every `campus_contacts_*.csv`, one row each. First columns: Name, College, **Record type** (College / Corporate /
Student), Email, **Phone 1, Phone 2, Phone 3** (a cell with two numbers is split; 10-digit mobiles, 0-prefixed
landlines), **Number type** (Mobile / Landline / Mobile + Landline / Toll-free / Other / No number), then the
extractor's own columns (its phone cell kept as "Phone (as extracted)"). Caption: totals, new this run, problems.

### Schedule
launchd `com.sandeep.campus.hiring.daily1635` -> `Launchers/scheduled_campus_hiring.sh`: starts 16:35, waits for other
jobs until 16:55 at the latest, hard stop 17:20 (15 min before ADP 17:35). Loaded only after the setup + test.

### Script 10 on the Mac (rewritten 2026-12-21)
`10_Clean_Contacts_CSV/clean_contacts.py` + `overrides.csv` (75 fixes, rebuilt from Sandeep's hand-cleaned
`csv/campus_contacts_1401_clean.csv` plus his answers of 21 Dec). The scheduled job runs it after extraction and
sends **`csv/campus_contacts_clean.csv`** (College + Corporate, all runs merged) on Telegram; Unclear rows go to
`csv/campus_contacts_unclear.csv` (kept separately). Check against the hand file: `python3 clean_contacts.py --check
csv/campus_contacts_1401_clean.csv` -> 189 of 190 same (Abbhishek is Corporate on purpose, answer 2a).
Rules from the answers (apply to every future extract): a hiring requirement is posted by a corporate; training
institutes are corporates; a college name never ends with .com; unclear college -> "not clear"; people in Title
Case, college short forms in capitals; Email 1 / Email 2; Unclear rows in a separate file.
`09_Full_Automation/build_cumulative.py` is retired (`.replaced_by_script10`).

### Script 08 fixes on the Mac (2026-12-22, instructions 1a-1i)
Backup: `move_and_extract.py.bak_20261222_before_fixes`.
- 1a phones / emails stay with the person who wrote them: the post ends where the first comment starts; a phone
  already on another person's row is no longer merged; the post's college goes only to the poster's own row.
- 1b College stops at the end of the name (', we would ...', ' and coordinated ...'); after ' of ' only words that
  belong to an institution; person names and cut pieces rejected; open brackets closed; 'Dr. X' kept whole.
- 1c '(from email)' -> a known college name, or blank. 1d the share menu ('Copy') is skipped.
- 1e a LinkedIn sign-in page is a failed save (the post is opened again next run).
- 1f/1g Script 08 writes Record Type and Phone 1-3 / Phone Status itself (same rules as Script 10); landlines
  found (0755-2345678, 022 2345 6789, +91 80 2345 6789); a commenter with no contact details is no longer
  'College - likely (phone only)'.
- 1h the full comment / post text is stored (up to 30,000 characters). 1i names cleaned ('... Post', headlines).
- New columns are added to older files without a rebuild (the saved pages were not copied to the Mac).
- Rows polluted on Windows (e.g. Kaushiki Shukla with NIT Mizoram's number) stay in the raw files; the clean file
  corrects them through overrides.csv. New extracts no longer create such rows.
- Without the SingleFile setup the search step no longer stops: it saves the results pages itself.

### Status 22 Dec 00:53
Schedule ON (16:35). Test run (one query): Google blocked the first search (fresh, signed-out Edge) -> searches
stopped, 45-min cool-down; posts (66) and profiles (111) read; clean CSV sent on Telegram. Advised: sign in to
Google once with RUN_1_Setup_Browser.command.
