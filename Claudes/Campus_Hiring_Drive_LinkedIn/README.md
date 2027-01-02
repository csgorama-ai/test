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
SingleFile (installed 25 Dec 2026 in the Campus Edge, profile `~/Downloads/Claudes/Campus_Hiring_Drive/edge_profile`)
saves into **`/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/07_Automated_Search_Launcher/downloads`** - the
Campus Edge's download folder is set to it (Script 07 setup), with SingleFile's "save to the downloads folder" option.
Checked by Sandeep on 25 Dec. Fallback (2026-12-25): if a page ever lands in `~/Downloads` instead, Script 07 / 9 move
the pages of the run's campus searches from there into this folder, and Script 08 takes campus pages from there into
`inbox/`; other downloads are left alone.
SingleFile settings: file format HTML; default file name template `{page-title} ({date-locale} {time-locale}).html`
(the name does not matter - pages are recognised by their address); keep the page-info comment with the `url:` line.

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

## Rule: every run adds to the existing data (user 2026-12-25)

Every execution of the Campus project (the Campus Script, scheduled or on demand) generates a **fresh file**, and that
file **carries all the existing data forward**. Nothing found in an earlier run is lost. Each contact found in the new
run is either an **update** of a row that is already there or an **insert** of a new row. Keep it this way in any change.

How it works today:
1. **Fresh file per run** (Script 08, `assign_csv_paths()`): the run writes `csv/campus_contacts_HHMM.csv` and
   `csv/campus_posts_HHMM.csv`. Before anything is extracted, the newest earlier file is copied in, so the new file
   starts with all existing rows. If a file with the same HHMM already exists (same time on an earlier day), the run
   continues in that file, which already holds everything.
2. **Update or insert** (Script 08, `Database.add_block()`): a contact is matched to an existing row by email, then
   phone (same person), then LinkedIn profile, then name + college.
   - Match found: **update**. A missing college or name is filled in, and a Google headline is replaced by the real
     author's name. Values already there are not wiped.
   - No match: **insert** a new row.
   Posts are matched by Post ID the same way.
3. **Clean file** (Script 10, `clean_contacts.py`): reads every `campus_contacts_HHMM.csv`, merges them into one row
   per person (the newer "Last seen on" wins for each field, and emails and phones from all files are kept), and
   writes `csv/campus_contacts_clean.csv`, the cumulative file. The WhatsApp project reads this file
   (`Claudes/WhatsApp_Posters`). It never re-messages a number that is already in its `data/sent.db`.

The raw `campus_contacts_HHMM.csv` files are never edited by hand and never deleted. Hand fixes go in `overrides.csv`.

## Email campaign is paused during the on-demand run (user 2026-12-25)
`Run_Campus_Script_OnDemand.command` pauses any running email campaign (`elasticmail ... send_emails.py`, e.g.
campaign 9) when it starts (`kill -STOP`) and resumes it when it ends, also after Ctrl+C or a closed window
(`kill -CONT`). Each email is recorded as sent, so nothing is lost or sent twice. If the window is force-quit and the
emails stay paused: `pkill -CONT -f send_emails.py`.

## Search queries (8) and the control search (2026-12-25)
The 8 phrases are in `07_Automated_Search_Launcher/campus_queries.py` (one phrase each, plus `after:` / `before:` for the
days not covered yet, at most the last 5). When a search comes back empty, Script 9 runs ONE control search to tell a
real empty page from a Google block: now `site:linkedin.com/posts/ "campus placement"` (was plain `hiring`, user: not
campus related). Nothing from the control search is saved.

## LinkedIn profiles are not opened; public IP on Telegram (user 2026-12-25)
- Only the LinkedIn **posts and their comments** are read (that is where the emails and phones are). Profiles are no
  longer opened (`save_missing_profiles()` returns early; on 25 Dec 51 of 56 profiles were LinkedIn's sign-up page).
  `CAMPUS_OPEN_PROFILES=1` turns it back on. Posts open in Edge InPrivate; LinkedIn's login pop-up is on top, the
  post text and comments behind it are read (25 Dec: 20 of 20 posts had their content).
- The Telegram message (CSV caption and the FAILED message) ends with "Public IP of this run: <ip>". The on-demand
  launcher passes the IP it saw at the start (`CAMPUS_PUBLIC_IP`); otherwise it is looked up at the end.
- 2026-12-26 (user): 1-2 min between searches (`QUERY_GAP = (60, 120)`, was 20-45 s); an empty page is no longer
  reloaded and not loaded a second time - one control search 6-15 s later decides "empty" or "blocked".

## Time window 22:00-23:00, hard stop 60 min (user 2026-12-29; was 19:00-20:00 from 27 Dec)
The Campus Script owns 19:00-20:00 (was 19:00-21:00; the 26 Dec run took 14 min). `Run_Campus_Script_OnDemand.command`
stops the run 60 min after it starts (was 75). From 20:05 the evening Instagram runs use the time after it.

## Dynamic rescheduling - start any time 19:00-22:00 (user 2026-12-30, option A)
The Campus Script has no fixed time. When Sandeep starts `Run_Campus_Script_OnDemand.command` between 19:00 and 22:00:
1. Every scheduled job due from that moment until midnight is HELD (today only) - `Launchers/campus_reschedule.py hold`.
2. A job that is already running is allowed to finish (up to 100 min); the hotspot switch and the searches wait for it.
3. The Campus run (hotspot -> searches -> CSV -> back to Misty_5G).
4. Every held job runs again at its normal time + the delay: 45 min, or the real time since the start when longer
   (same delay for all, so the evening keeps its order - option A). A background runner loads each schedule again
   and starts the job at its new time; from the next day every schedule is normal. Fixed end times move too
   (Instagram stop, MP replies window) via `Launchers/shift_next_run.txt`.
5. Telegrams: at the start (what is postponed, what it waits for), at both Wi-Fi switches, at the end (new times).
Started before 19:00 or after 22:00: nothing is moved. Safety net: the half-hourly status job runs
`campus_reschedule.py failsafe` (held schedules come back if the runner is gone). Preview: `campus_reschedule.py plan --at 19:30`.
Past runs (22-29 Dec): 3, 39, 45, 45, 14, 27, 29 min - 45 min fits most; the hard stop stays 60 min.
Reminder: 19:00 (was 21:55). Tested 30 Dec with a dummy job (held at 20:10, started 20:12 with a 2-min test delay).

## Wi-Fi switch built in (user 2026-12-29)
`Run_Campus_Script_OnDemand.command` switches the Wi-Fi itself (`/Volumes/Seagate/Launchers/Switch_WiFi.command`):
- START: to the phone hotspot **Cookie**. If it is not found or has no internet, the Campus Script does NOT run
  (the Mac stays on the home broadband) and a Telegram says so with the ACTION to turn the hotspot on.
- AFTER THE GOOGLE SEARCHES (user 2026-12-31): as soon as Step 1 (`search_unattended.py`) is done,
  `run_full_automation.py` switches back to **Misty_5G**. The LinkedIn part (Step 2), the report, the CSV Telegram
  and the email run on the home broadband. Only the launcher turns this on (`CAMPUS_HOME_AFTER_GOOGLE=1`). If the
  switch fails, the run goes on over the hotspot.
- END (also after Ctrl+C or the 60-min hard stop): back to **Misty_5G** if it is not there already (the safety net;
  no second Telegram when the early switch worked).
- A Telegram at both switches ("Internet switched: phone hotspot" / "... home broadband", with the public IP);
  a WARNING if it cannot switch back.
Sandeep only turns the phone hotspot on and starts the script. The 19:00 reminder says so.

## Same IP as yesterday -> Telegram warning (user 2026-12-27)
At the start, `Run_Campus_Script_OnDemand.command` compares this run's public IP with the IP of the last run on an
earlier day (the `on demand, public IP` lines in `Launchers/logs/scheduled_campus_hiring.log`). Same IP -> Telegram
"WARNING - Campus Script: same IP as yesterday" with the ACTION to switch the phone's mobile data (or flight mode)
off and on and start again. The run is not stopped. A new IP is only noted in the Terminal; an unreadable IP is not compared.

## Daily 19:00 reminder (user 2026-12-30; was 21:55 on 29 Dec)
launchd `com.sandeep.campus.reminder.daily1900` -> `~/Downloads/Claudes/helper_scripts/campus_reminder_daily1900.command`
sends a Telegram "ACTION - Campus Script on mobile data" with the steps and the Terminal command. The run itself is
always started by Sandeep. No reminder when a mobile-data run is already going. Log: `Launchers/logs/campus_reminder.log`.

## The CSV also goes by email (user 2026-12-26)
After the Telegram step, `run_full_automation.py` (`email_csv()`) emails `csv/campus_contacts_clean.csv` to
**placementhub.support@gmail.com** (subject "Campus hiring drive contacts - <date>", the Telegram caption as text).
Sender: jainsandeep729@gmail.com with its Gmail app password (`ATS/email_config729.json`, never printed) - until a
separate Google app password exists. If the email fails, a Telegram says so (the CSV is still on Telegram).
First use: the next Campus run.

## Only one run at a time (user 2026-12-29)
The launcher checks first - before any Wi-Fi switch, Telegram or pause of other jobs - that no other Campus run is
going: (1) a lock `/tmp/campus_launcher.lock` with the pid of the running launcher (a stale lock of a finished run
is taken over), (2) no Campus process running (`scheduled_campus_hiring.sh`, `run_full_automation.py`,
`search_unattended.py`, `move_and_extract.py`), e.g. one started some other way. Either one -> "ALREADY running -
this copy stops now (no Wi-Fi switch)". Reason: 29 Dec 20:24 a second copy switched the Wi-Fi back to Misty_5G in
the middle of the first copy's run (Google CAPTCHA). Tested: both cases stop at once, the Wi-Fi is not touched.

## Colleges and corporates in separate files, India only, post date (user 2027-01-01)
Every run (and `python3 10_Clean_Contacts_CSV/clean_contacts.py`) now writes:

| File | What |
|---|---|
| `csv/campus_contacts_colleges.csv` | College contacts (all columns, plus Post Date / Organisation / Post Country). Sent on Telegram and by email |
| `csv/campus_contacts_corporates.csv` | Corporate contacts for the website: Corporate Name, Name, Profile URL, Post Date, Post URL, Poster / Title, Text, Post Country, Extracted on, Last seen on, Notes. **No phones, emails, phone status, Status, Found in, Source file, Post IDs or Saved Profile.** Sent on Telegram and by email |
| `csv/campus_contacts_clean.csv` | Both together, with the same name and columns as before (plus the 3 post columns). WhatsApp_Posters reads it |
| `csv/campus_contacts_unclear.csv` | Unclear contacts, as before |
| `csv/campus_contacts_not_india.csv` | Left out: posts from another country (kept for checking) |

- **College / Corporate:** DeepSeek reads the FIRST 200 CHARACTERS of the post (all of it when shorter) and the poster's
  name (`10_Clean_Contacts_CSV/post_classify.py`). It decides the type of the POSTER's row. Commenters keep the old
  rules. When DeepSeek says "Unclear", the old rules decide. `overrides.csv` still wins over both.
- **Corporate Name:** the organisation DeepSeek names for the post. For a corporate commenter it is the company email domain.
- **India:** a post is left out only when DeepSeek names another country AND nothing in the post points to India
  (+91 or an Indian mobile, a .in domain, Indian states or cities, Rs / LPA / lakh ...). Country "Unknown" is kept.
- **Post Date:** the date LinkedIn published the post (JSON-LD `datePublished` of the saved page, else decoded from the
  activity id in the post URL). "Extracted on" stays the date we found it.
- **DeepSeek pace:** 15 posts per request, 6-15 s apart. Each post is classified once (cache `data/post_classes.db`).
- **Sign-in pop-up:** the LinkedIn "Sign in to view more content" pop-up is now closed (Dismiss button) on every post page.
- Backups of the changed files: `*.bak_20270101_split` (clean_contacts.py, run_full_automation.py) and
  `move_and_extract.py.bak_20270101_modal`.

### Update 1 Jan 2027 evening (user)
- **Hiring check:** DeepSeek now reads the FIRST 300 CHARACTERS (was 200) and also answers "is this a hiring post?".
  Posts that are not about hiring (opinions, news, tips, selling to colleges, year-end posts ...) are left out, into
  `csv/campus_contacts_not_hiring.csv`. A post shorter than 60 characters is never left out (too little to judge).
- **Company and country of the poster from Google (Step 1b, `09_Full_Automation/google_profile_lookup.py`):**
  LinkedIn shows logged-out visitors a sign-up page for most profiles, so they are not opened. On the hotspot, right
  after the post searches, Google is searched for each poster's profile link. The result title "Name - Title -
  Company | LinkedIn" and its snippet ("Experience: ..." / "Location: ...") give the company and the location. This
  is approximate by design (user: correct it over the next days). Up to 20 profiles per run, 45-90 s apart. The cache
  is `data/profile_lookup.db`.
- **Country fallbacks:** the LinkedIn link prefix (`in.linkedin.com` = India), then DeepSeek on the organisation name,
  then the Google location.
- **Live progress:** the Campus window shows each step with an overall percentage (`09_Full_Automation/campus_progress.py`).
- **Second run on the same day:** `touch /Volumes/Seagate/Launchers/campus_force_once.flag` before starting. The run
  then searches the covered days again (`--force`), and the flag removes itself.
