# ADP: ADP Recruiting jobs (myjobs.adp.com)
Finds open jobs on ADP Recruiting career sites (`myjobs.adp.com/<site>/cx`, the application runs on `recruiting.adp.com`), applies to the ones whose title matches `config/search_terms.json`, and later finishes applications that ADP reports as incomplete. ADP needs the shared user id and a one-time code that is read from Gmail, so this is not a pure guest form. Each employer has its own career site (769 sites known).
Last updated: 2026-12-14.
## What it does
| Step | Script | Time | What |
|---|---|---|---|
| 1 pull | `01_Pull_Jobs/pull_adp_jobs.py` | 02:00 | finds career sites (Internet Archive index), reads each site's open jobs, keeps titles that match, writes `links_pulled.txt` |
| 3 follow-up | `03_Followup_Incomplete/followup_incomplete.py` | 17:35, first | reads ADP "incomplete" mails in Gmail, checks eligibility of each job, retries the eligible ones through `apply_adp_job.py --retry` |
| 2 apply | `02_Apply_Jobs/apply_adp_job.py` | 17:35, after the follow-up | applies to the pulled links, live |
The whole 17:35 run has an 80-minute hard stop. The follow-up gets 45 minutes of it. New jobs are started only if more than 5 minutes are left.
## Steps of one application
1. Job page, Apply, shared email, one-time code from Gmail (`shared/otp.py`), Employer Privacy Policy "Agree".
2. Multi-step form on `recruiting.adp.com`. Each step fills known fields from `applicant.json`, uploads the CV, answers questions, clicks Next.
3. Submit is clicked only with `--live`. A required field that stays empty, or a step that does not advance, ends the job as `needs_review` (the step name is saved in `step`).
4. Answer order for every question: `answers.json` rule, then DeepSeek (`shared/llm_answer.py`), then the option that keeps the application in consideration (user decision 2026-12-07).
5. Abroad answers: the job location decides India or abroad. Outside India the `abroad` part of a rule is merged in (authorised to work, sponsorship, salary in USD).
6. A visible captcha is never solved: the job gets `captcha` or `captcha_at_submit` and is skipped. Marketing and talent-community boxes are never ticked.
## Follow-up and eligibility
- Searches Gmail (read-only IMAP, last N days) for ADP mails "profile is incomplete", "Additional Information Needed", "More information is required", "complete your application".
- Matches each mail to a job by requisition number and title. A mail without a title is never matched. Excluded titles and jobs submitted after the mail are skipped.
- Reads each job page first and checks eligibility with `shared/eligibility.py` (location, visa, citizenship, clearance, relevance). Verdicts are cached in `ATS/data/eligibility.json`.
- Not eligible jobs are left unfinished and reported with one Telegram message, each job once. `--no-eligibility` turns the check off.
- ResponseHandler leaves ADP "Additional Information Needed" mails to this step.
## Files
| Path | What |
|---|---|
| `01_Pull_Jobs/pull_adp_jobs.py` | career-site discovery and job pull |
| `02_Apply_Jobs/apply_adp_job.py` | the apply flow (1248 lines). Backups `.bak_20261209_restored`, `.bak_20261212`, `.bak_20261213`; `.broken_1024` is a broken copy, not used |
| `03_Followup_Incomplete/followup_incomplete.py` | follow-up of incomplete applications |
| `_probe/` | one-off probe scripts used while building; output in `_probe/out/`. Not scheduled |
| `data/apply_results.jsonl` | one row per attempt (`job`, `live`, `company`, `title`, `status`, `error`, `step`, `finished`). 145 rows: 49 live `applied`, 44 live `needs_review`, 15 live `skipped`, 5 live `failed`, 32 dry-run rows |
| `data/companies.txt` | known career-site names, cumulative (769) |
| `data/sites_read.json` | site -> last read time and job count; the oldest site is read first |
| `data/pulled_jobs.jsonl` | matching jobs with location (786) |
| `data/links_pulled.txt` | job-details URLs for `--links-file`, newest first, applied removed (758) |
| `data/links_incomplete.txt` | links written by the follow-up step |
| `data/live_batch*.txt`, `live5.txt`, `test3.txt` | hand-made URL lists from earlier tests; the schedule does not read them |
| `logs/<yyyymmdd_hhmmss>/run.log` | one folder per apply run, with numbered step screenshots (81 folders) |
| `logs/pull_adp.log` | pull log |
| `/Volumes/Seagate/Launchers/scheduled_adp.sh` | scheduled run: `pull` or `apply [max_jobs]`; waits up to 60 minutes for other automations (apply only), else sends a "SKIPPED" alert; exits at once while an Instagram event campaign runs |
| `/Volumes/Seagate/Launchers/logs/scheduled_adp.log` | launcher log |
| `~/Downloads/Claudes/helper_scripts/adp_pull_scheduled_daily0200.command`, `adp_apply_scheduled_daily1735.command` | opened by launchd in Terminal; close their own window |
| `~/Library/LaunchAgents/com.sandeep.ats.adp.pull.daily0200.plist`, `com.sandeep.ats.adp.apply.daily1735.plist` | schedule |
Shared code: `shared/human.py` (pacing), `shared/otp.py` (Gmail code), `shared/llm_answer.py` (DeepSeek), `shared/eligibility.py` (follow-up check), `shared/dns_pin.py` (resolves ADP hosts through 1.1.1.1 / 8.8.8.8, the home router's DNS fails now and then). Config in `ATS/config`: `applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md`, `settings.json`. Login and mail files `ats_credentials.json` and `email_config729.json` are gitignored; their values are not written here. `shared/guest_answers.py` is not imported by ADP.
## Usage
Run from `/Volumes/Seagate/Claudes/ATS`. Dry run is the default: every step is filled and Submit is not clicked.
```
python3 ADP/01_Pull_Jobs/pull_adp_jobs.py --max-pages 10 --max-sites 120
python3 ADP/01_Pull_Jobs/pull_adp_jobs.py --skip-crawl                 # only re-read sites already in data/companies.txt
python3 ADP/02_Apply_Jobs/apply_adp_job.py --job https://myjobs.adp.com/<site>/cx/job-details/<id>
python3 ADP/02_Apply_Jobs/apply_adp_job.py --links-file ADP/data/links_pulled.txt --max 15 --live --hard-stop-minutes 80
python3 ADP/02_Apply_Jobs/apply_adp_job.py --job URL --live --retry     # also a job already marked applied
python3 ADP/03_Followup_Incomplete/followup_incomplete.py --days 3 --list-only
python3 ADP/03_Followup_Incomplete/followup_incomplete.py --days 3 --live --hard-stop-minutes 45
```
- `pull_adp_jobs.py`: `--skip-crawl`, `--max-pages` (default 20), `--max-sites` (default 120).
- `apply_adp_job.py`: `--job` (repeatable), `--from-links` (`Survey/links_adp.txt`), `--links-file`, `--max` (default 5), `--live`, `--retry`, `--hard-stop-minutes` (0 = no limit).
- `followup_incomplete.py`: `--days` (default 7), `--live`, `--list-only`, `--hard-stop-minutes`, `--no-eligibility`.
Do not start these while a scheduled run is going: one automation at a time.
## Schedule
| Run | launchd label | Time | Command |
|---|---|---|---|
| pull | `com.sandeep.ats.adp.pull.daily0200` | 02:00 | `scheduled_adp.sh pull 15` |
| follow-up + apply | `com.sandeep.ats.adp.apply.daily1735` | 17:35 | `scheduled_adp.sh apply 15`: follow-up (45-minute hard stop), then apply in the rest of 80 minutes |
- Apply waits for Twitter, LinkedIn, Naukri, Workday, the ATS pull, Breezy and the guest ATS runs. The pull does not wait.
- The Breezy run at 18:00 waits for ADP, so the 80-minute stop also limits Breezy's wait.
- At the end one alert "ADP run finished: N applied" goes out through `shared/common.notify`.
## Rules it follows
- Human speed (AGENTS.md section 3): `shared/human.py`, values in `ATS/config/settings.json` -> `human_pace` (60-150 s between applications, 6-15 s between page loads, 3-7 s after each step, 0.6-1.8 s before clicks, 60-140 ms per key).
- At most 4 sign-in / one-time-code requests per site per hour, counted across all runs (`signin_allowed`, state in `ATS/data/signin_log.json` and `site_blocks.json`). On "too many attempts", HTTP 429 or a block page the site is paused for 45 minutes (`SiteBlocked`). No workaround.
- Jobs already in `apply_results.jsonl` are not applied to twice, except with `--retry`.
- Title filter: `apply_title_keywords` must match and `apply_title_exclude` must not.
## History
- 2026-12-07: user decision: pick the answer option that maximises the chance of being considered.
- 2026-12-09: first live runs (14 applied); DNS workaround `shared/dns_pin.py`; human-speed rule built in.
- 2026-12-11: second live batch (11 applied).
- 2026-12-12: follow-up reads all ADP wordings, never matches a mail without a title, skips excluded titles; follow-up added to the 17:35 run with a 45-minute hard stop inside 80 minutes; answer rules for "authorised to work without sponsorship", Phone Type, Mailing Address lines, "Other" source = LinkedIn, all days of the week; `apply_title_exclude` extended; scheduled jobs skip while the Karwaan Instagram campaign runs.
- 2026-12-13: eligibility check in the follow-up (page read first, not eligible jobs left unfinished, one Telegram). Abroad answers were ignored in the rule lookup; fixed.
- 2026-12-14: fixes in `apply_adp_job.py` (comments dated 2026-12-13 in the code): Phone Type, Country and State dropdowns are picked by a real mouse click on the visible list; resume upload through the Documents arrow icon; step detection by step name and field labels when the page shows no heading; abroad answers (USD salary) used.
## Open
- Some ADP companies list follow-up "Tasks" after applying. These are not handled yet (also noted in ResponseHandler).
- Many `needs_review` rows stop at "Preliminary Questions", "Select Source", "Contact Information" or "Employment History", or have no step recorded.
- ADP can call an application incomplete even after a "Thank you!" page, so the `applied` count is an upper bound until the follow-up has run.
- The result rows of the 2026-12-14 fixes are too few to judge them yet (2 rows dated 2026-12-14 when this was written).
- Needs the Seagate disk; the scripts exit with an error if `/Volumes/Seagate/Claudes/ATS/ADP` is missing.
