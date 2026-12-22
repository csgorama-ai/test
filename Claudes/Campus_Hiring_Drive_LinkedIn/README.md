# Campus Hiring Drive — LinkedIn Google search

Separate project for **campus hiring / TPO** LinkedIn posts. No job-application emails.

Copied from the LinkedIn recruitment tooling, but only:

| Script | Launcher | Purpose |
| --- | --- | --- |
| **04** | `04_Generate_Status_Report\RUN_04_Generate_Campus_Hiring_Status_Report_HTML.bat` | HTML status report (coverage, contacts, posts) |
| **07** | `07_Automated_Search_Launcher\RUN_07B_Run_Daily_Searches.bat` | Open campus Google searches in Edge; save with SingleFile |
| **08** | `08_Move_Downloads_And_Extract_CSV\RUN_08_Move_And_Extract_Campus_Contacts.bat` | Move Google SingleFile HTML here, open LinkedIn posts and profiles, **save each as SingleFile-style HTML**, extract **Name / College / Email / Phone / Profile URL** to CSV |
| **09** | `09_Full_Automation\RUN_09_Full_Automation_Unattended.bat` | **Fully automatic, nobody at the PC:** searches + saving (07) → extraction (08) → report (04), with hang / crash restarts |

Scripts 01–03 (dashboard, send mail, scrape-and-send) are **not** included — this project does not send email.

## SingleFile download path

Unchanged on purpose. SingleFile still saves into:

`C:\Users\sandeep\Downloads\Claudes\Linkedin_List_i_n_Google_Search\07_Automated_Search_Launcher\downloads`

Script 07 reuses that Edge profile and folder. Script 08 moves campus pages from there into this project’s `inbox\`.

Do not run LinkedIn Script 07 and Campus Script 07 at the same time (same Edge profile / port). Campus Script 9 waits by itself for LinkedIn Scripts 7 / 9 / 10 and Campus Script 07; the LinkedIn scripts do not wait for Campus Script 9, so do not start one of them while Campus Script 9 is searching (about 10–15 minutes).

## Search cards

1. Campus Hiring Drive | Connecting with Colleges → `"CAMPUS HIRING DRIVE"`  
2. Campus Placement Drive Opportunity → `"Campus Placement Drive Opportunity"`  
3. Hiring Through Campus Placements → `"Hiring Through Campus Placements"`  
4. Campus Hiring Drive 2026-2027 | TPOs & TPCs → `"Campus Hiring Drive 2026"`  
5. Campus Hiring Drive 2027 → `"Campus Hiring Drive 2027"`  
6. Calling All TPOs → `"Calling All TPOs"`  
7. Connecting with Colleges → `"CONNECTING WITH COLLEGES"`  
8. We're Hiring Through Campus Placements → `"We're Hiring Through Campus Placements"`  

Edit phrases in `07_Automated_Search_Launcher\campus_queries.py`.

## Fully automatic run (Script 9)

`09_Full_Automation\RUN_09_Full_Automation_Unattended.bat` does the whole daily flow with nobody at the PC. Scripts 04, 07 and 08 are **not changed**; Script 9 loads and runs them.

1. **Searches** (`search_unattended.py`): the 8 campus queries (page 1) in the automation Edge, 20–45 s apart.
   - Each results page is saved by **SingleFile auto-save** into the usual downloads folder. If no file arrives within 40 s (auto-save off), the script saves the results page itself, as `Campus-Search (...).html` in the same folder, in a form Script 08 reads the same way. So nothing depends on clicking "Save all tabs".
   - A "no results" page is checked with a control search (`site:linkedin.com/posts/ hiring`, same days): if the control search has results, the campus search is genuinely empty; if not, it is a Google block.
   - **Google block** or a CAPTCHA that does not clear in 2 minutes: that query is dropped for this run, Edge is closed, a 3–5 minute rest, and a fresh Edge carries on with the next query.
   - Internet down: waits up to 1 hour. Google consent page: dismissed.
   - If LinkedIn Script 7 / 9 / 10 or Campus Script 07 is running (same Edge profile), it waits until that has finished.
   - Uses the correct Google date bounds (`after:` = first day − 1), so the first day of the window is included.
   - At the end the days are marked covered in `data\campus_hiring.db` (not with `--force`, `--no-record` or `--only`).
2. **Extraction** (`extract_resilient.py`): Script 08 unchanged — moves the saved pages into `inbox\`, opens the LinkedIn posts and profiles, writes `csv\campus_contacts_HHMM.csv` and `csv\campus_posts_HHMM.csv`. Its Edge repairs itself: a fresh Edge every 10 pages (so a tab never runs out of memory), and after a crash the same page is opened again instead of every later post failing.
3. **Report**: Script 04 with `--no-open` (written to `data\reports\`).

Each step is watched: if it prints nothing for a while (15 min searches, 10 min extraction, 5 min report) or ends with an error, it is ended together with the Edge it opened and started again (up to 3 times). It carries on from where it stopped: the searches keep their progress in `09_Full_Automation\run_state.json`, and Script 08 does not reopen posts or profiles it already has. If a step still fails, the next steps run on whatever was saved. The PC is kept awake.

Takes about 10–15 minutes for the searches, then a few minutes per batch of new posts for the extraction.

Test: `RUN_09T_Test_One_Query.bat` runs only "Calling All TPOs" (full 5-day window, days not recorded), then the extraction and report.

Flags: `--only TEXT`, `--force` (search the 5-day window even if covered; not recorded), `--no-record`, `--reset` (forget an interrupted run's progress), `--dry-run` (plan only), `--no-scrape` (extraction from Google snippets only, no Edge).

Log: `09_Full_Automation\logs\full_auto_YYYY-MM-DD.log` (everything), plus `09_Full_Automation\logs\run_YYYY-MM-DD.log` (searches).

Before the first run: the automation Edge must be set up once (`RUN_07A_Setup_Browser.bat`, or the LinkedIn project's already-set-up profile). SingleFile auto-save (right-click the SingleFile button > Auto-save > all tabs) is recommended but not required.

## Daily flow (attended)

1. `RUN_07B_Run_Daily_Searches.bat` → Save all tabs with SingleFile when it beeps  
2. `RUN_08_Move_And_Extract_Campus_Contacts.bat` → writes CSVs under `csv\`, saves each LinkedIn post under `saved_linkedin_posts\`, and saves profiles under `saved_linkedin_profiles\`

Optional: `--no-scrape` on Script 8 to import Google snippets only (no Edge InPrivate open of each post).

To refresh contacts from already-saved LinkedIn HTML (no browser):  
`python 08_Move_Downloads_And_Extract_CSV\move_and_extract.py --rebuild --no-scrape`

To reopen posts and rewrite the HTML snapshots: add `--rescrape`.

## Outputs

- `csv\campus_contacts_HHMM.csv` — Name, College, Email, Phone, and post context (HHMM = run time)  
- `csv\campus_posts_HHMM.csv` — one row per LinkedIn post (includes **Saved HTML** file name)  

- `csv\` — all contact/post CSV outputs  
- `inbox\` / `processed\` — Google search SingleFile HTML  
- `saved_linkedin_posts\` — one SingleFile-style HTML per LinkedIn post (manual check / reuse; Script 8 will not reopen a post that already has a usable file here unless `--rescrape`)  
- `saved_linkedin_profiles\` — one SingleFile-style HTML per poster/commenter LinkedIn profile  
- `scraped_text\` — plain-text dump of opened posts  
- `data\campus_hiring.db` — which search days Script 07 already covered  
