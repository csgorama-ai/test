# LinkedIn Jobs Automation (LinkedIn Easy Apply, Firefox, Sandeep)

Note on location: `/Volumes/Seagate/Claudes/LinkedIn_JobsAutomation` is a symlink to
`/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/shared/LinkedIn_JobsAutomation`.
This folder holds the shared modules, config, DBs and CV. The runner, the Firefox profile and the launchd plist live in the parent project
`/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79` (called "project 79" below).

## What it does
Applies to LinkedIn "Easy Apply" jobs for Sandeep in a dedicated Firefox profile. It searches India (geoId 102713980, Easy Apply filter, newest first) with a rotating keyword list, opens each job card, skips excluded or unsuitable jobs, and fills and submits the Easy Apply form. Free-text and dropdown questions are answered from a stored FAQ DB, and from an AI model when the FAQ has no answer. The application e-mail on forms is jainsandeep729@gmail.com. The LinkedIn login is the account in `config/account_firefox.json` of project 79. No password is stored in project files: the session is the cookie saved in the Firefox profile.

## Status
Checked 2026-12-12 against the logs and `data/linkedin_jobs.db`:
- Today's 07:00 run started at 07:45 (the helper waited for the Instagram campaign) and ended 10:28 with code 0: "Cycle 1: 5/5 waves clean", wave results 6, 4, 4, 1, 3 = 18 Easy Applies. Wave 5 ended on its own hard stop and was counted as a normal end.
- `job_applications` has 9028 rows in total. Rows per day (all statuses): 12 Dec 136, 11 Dec 130, 10 Dec 154, 9 Dec 66, 8 Dec 117, 7 Dec 44.
- Status mix on 12 Dec: applied-easy 16, failed-easy 4, skipped-excluded-card 95, skipped-unsuitable 21.
- Other tables: `cycle_results` 353 rows, `excluded_companies` 12, `manual_intervention_jobs` 34, `easy_apply_resume` 1, `pagination_state` 1.
- Not verified: the 12 Dec DB count of applied-easy (16, counted by date at the time of this check) is lower than the 18 in the run log; the reason was not checked.

## Schedule
- launchd label: `com.sandeep.linkedin.easyapply.daily0700` (`~/Library/LaunchAgents/com.sandeep.linkedin.easyapply.daily0700.plist`, copy in `launchd/` of project 79). `StartCalendarInterval` Hour 7, Minute 0, TZ Asia/Kolkata.
- The plist opens Terminal on the helper `/Users/sandeepjain/Downloads/Claudes/helper_scripts/linkedin_scheduled_daily0700.command` (background jobs cannot read ~/Downloads, Terminal can).
- The helper first waits up to 90 minutes while `scheduled_instagram.sh` or `college_suite` is running (the morning Instagram campaign), then runs `src/run_double_prove_cycles.sh` of project 79, and closes its own Terminal window at the end.
- There is no `/Volumes/Seagate/Launchers/scheduled_*.sh` for LinkedIn. The helper calls the project script directly.
- Hard stop: each wave stops by itself after a random 18 to 22 minutes. A whole run is 5 waves with 15 minutes idle between them (about 2.5 hours, done by about 09:30 to 10:30). `LINKEDIN_CYCLES=2` adds a second cycle after a 15-minute buffer, only on request.
- The Naukri scheduler waits for other automations (see the Naukri READMEs); this job itself only waits for Instagram.
- Launchd stdout/stderr: `/tmp/linkedin_daily0700_launchd.out.log` / `.err.log`, and the helper writes `logs/launchd_daily0700.out.log` / `.err.log` in project 79.

## How to run by hand
All commands from project 79:
```bash
cd "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79"

# the same thing the 07:00 job runs: 1 cycle = 5 waves
zsh src/run_double_prove_cycles.sh

# two cycles
LINKEDIN_CYCLES=2 zsh src/run_double_prove_cycles.sh

# a single one-shot run, no wave schedule
LINKEDIN_WAVE_MODE=0 python3 src/run_easy_apply_firefox.py

# wave schedule without the shell wrapper
python3 src/run_easy_apply_firefox.py

# launchd control
zsh src/install_daily_0700_launchagent.sh
launchctl print gui/$(id -u)/com.sandeep.linkedin.easyapply.daily0700 | head -40
launchctl bootout gui/$(id -u)/com.sandeep.linkedin.easyapply.daily0700
```
`run_double_prove_cycles.sh` kills any older `run_easy_apply_firefox.py` first, so do not start it while the 07:00 run is going. Doing it by hand outside a daily window follows the same one-automation-at-a-time rule: check that no other automation runs.

## Files
Project 79 (`/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79`):
- `src/run_easy_apply_firefox.py` (894 lines): wave runner and entry point.
- `src/firefox_session.py` (489 lines): starts Firefox with Marionette and attaches Selenium; `src/chrome_session.py` supplies the login wall and `li_at` cookie checks.
- `src/run_double_prove_cycles.sh`: wrapper with `caffeinate`, logs to `logs/double_prove_cycles_<stamp>.log`.
- `src/arm_double_prove_overnight.sh`, `src/install_daily_0700_launchagent.sh`, `keep_awake.sh`, `unattended_prove_watch.sh`: helpers. `src/smoke_test_*.py`: profile and Google account switch tests.
- `config/account_firefox.json` (account, application e-mail, Firefox path, profile path, Marionette port, jobs search URL, DB path, `easy_apply_start_page` 2); `config/account_firefox_b.json` (second account, not used by the daily job).
- `firefox_user_data/`: the Firefox profile (git-ignored). Marionette port 2828 (same port as Sandeep Naukri; they never run together).
- `batch/LinkedIn_EasyApply_Jobs_SandeepFirefox_79_79.bat`: old Windows launcher, not used on the Mac. `README.md` there is the old Windows text; `README_MAC.md` has the Mac transfer notes.
- `logs/` (cycle and launchd logs) and `logs_and_reports/` (per-wave `easy_apply_firefox_<stamp>.log`, kept 7 days).

This folder (`shared/LinkedIn_JobsAutomation`):
- `src/Zlinkedin_jobs_apply.py` (6058 lines): the Easy Apply engine (card scan, suitability check, modal and form filling, AI answers, daily-limit detection). `src/jobs_page_screenshots/` holds debug screenshots.
- `suite_scripts/src/`: `Zlinkedin_config.py`, `Zlinkedin_db.py`, `Zlinkedin_prompts.py`, `Zlinkedin_suite.py`, `Zlinkedin_tasks.py`, `Zlinkedin_utils.py`, `nvidia_llm.py`. `suite_scripts/logs_and_reports/` holds success and failure screenshots.
- `config/`: `common_keywords.json` (`search_keywords_lists` = 3 rotating lists, `search_keywords`, `included_keywords`), `exclusion_keywords.json`, `category_limits.json`, `linkedin_limits.json` (weekly_comment_limit 150), `email_config.json` (credentials, not printed), `naukri_filters.json`.
- `data/linkedin_jobs.db` (jobs, cursors, results) and `data/job_faq.db` (FAQ answers).
- `CV/Profile SandeepJain.pdf`, `CV/Profile_Sandeep_Sep26.txt`: CV used for answers.
- `logs/`: `linkedin_suite_<stamp>.log`, one per suite run.

Outside this folder (parent `shared/`): `ntfy_notifier.py`, `keysai/` (DeepSeek key file), `nvidia_keys/` (NVIDIA keys, set through `NVIDIA_KEYS_DIR`), `CRM/Configs/common_exclusions.db`, `Job_Application_FAQs/`.

## How it works
1. `run_double_prove_cycles.sh` sets PATH, writes a log, kills stale runners, and runs `python3 src/run_easy_apply_firefox.py` under `caffeinate -dims` with `LINKEDIN_PROVE_CYCLE=1`.
2. `run_wave_schedule()` runs 5 waves. Each wave gets a random hard stop of 18 to 22 minutes (timer thread). Between waves Firefox is closed and the script sleeps 15 minutes.
3. Each wave (`main()`): checks the shared jobs DB, seeds or reads the shared Easy Apply cursor (page and keyword, default start page 2), starts Firefox with Marionette on 2828 using the profile in `firefox_user_data/`, and checks the LinkedIn session cookie. If a login wall shows, it waits for a manual sign-in in the open window and does not type a password.
4. It reloads `Zlinkedin_jobs_apply` and sets the wave limits: scan scope 0.35 of the keyword list, `MAX_JOBS_PER_CYCLE` 20, up to 3 attempts. Wave 1 force-applies the first 1 job without the fitment check (`FORCE_APPLY_TARGET`); waves 2 to 5 use fitment only.
5. Today's keyword list is chosen by day of month (`(day-1) % 3`). For each keyword it opens the Easy Apply search, scans cards, skips jobs already in `job_applications` (by id and by title), excluded companies and keywords, and unsuitable titles (AI check).
6. For each suitable job it opens the Easy Apply modal, fills the steps, answers questions from `job_faq.db` or the AI (NVIDIA / DeepSeek), uploads or keeps the CV, submits, and records `applied-easy`, `failed-easy`, `skipped-*` or a manual-intervention row.
7. If LinkedIn shows the daily Easy Apply limit, the remaining waves are cancelled and the run ends with an error summary.
8. A wave that reaches its own hard stop counts as a normal end (`_HARD_STOP["fired"]`, change of 2026-12-11), so the next wave still runs. A wave that fails for another reason aborts the schedule.
9. At the end one combined summary goes out through `ntfy_notifier.py`, which uses the shared gate (`shared/ntfy_gate.py`). No e-mail report is sent; `send_report_email` is a no-op.

## Rules it follows
- Human pace: 60 to 150 s after each application (`_POST_APPLY_LO/HI` 60 to 150), 8 to 14 s after a results page or a job-card open (`PAGE_NAV_COOLDOWN` and `JOB_OPEN_COOLDOWN`), delays through `human_delay`, no parallel requests, one Firefox, one tab of work.
- No sign-in is automated: the session is reused. At most 4 sign-ins per site per hour; a manual sign-in counts.
- On a block page, HTTP 429, "too many attempts" or the daily-limit page: stop that site, wait at least 45 minutes, then one single retry. Never work around a block.
- One automation at a time: the 07:00 helper waits for the Instagram campaign (up to 90 min).
- Alerts only at the end of the run, through the shared gate: conclusion messages only, one combined message per 2-hour window.

## Known issues / limits
- Several `Zlinkedin_jobs_apply.py` settings are lower than their comments say (for example `PAGES_PER_CYCLE` 1 and `MAX_JOBS_PER_CYCLE` 20 "after a LinkedIn warning"); the defaults were set after a LinkedIn limit warning.
- Wave 4 of 12 Dec had only 1 Easy Apply; waves can end with few submissions when most cards are already in the DB or excluded. Failures seen in logs: modal never opened, modal lost, stuck on a page, missing footer buttons (screenshots in `suite_scripts/logs_and_reports/`).
- When the Firefox connection dies at the hard stop, the log fills with urllib3 "Connection refused" retry lines. This is the expected close of the browser.
- The runner still uses the "prove" wording ("PROVE 100% CLEAN"); the planned scale-up to 4 applies and 30-minute gaps (comment in the script) has not been done.
- Marionette port 2828 is shared with Sandeep Naukri; do not run both at once.
- The project README.md and `batch/*.bat` are the old Windows files. `README_MAC.md` still lists Windows path rewrites as TODO; the config already has Mac paths.
- The `E:\Claudes\...\firefox_user_data` folder in project 79 is an empty leftover from the Windows copy.

## History
- 2026-11-28: shared modules copied into `shared/` for the Mac move (README_MAC.md).
- 2026-12-03: project 79 daily 07:00 prove-cycle schedule started (arm_double_prove_overnight logs 12-03/12-04).
- 2026-12-05: Mac LaunchAgent `com.sandeep.linkedin.easyapply.daily0700` added (`launchd/` copy and `README_MAC.md` schedule section).
- 2026-12-06: plist edited (`com.sandeep.linkedin.easyapply.daily0700.plist.bak_20261206`).
- 2026-12-08: `run_double_prove_cycles.sh` changed to one cycle of 5 waves by default (`.bak_20261208`).
- 2026-12-09: `run_easy_apply_firefox.py` backup (`.bak_20261209`) and helper `linkedin_scheduled_daily0700.command` (`.bak_20261209`) were changed; the 60 to 150 s post-apply pause follows the human-speed rule of 2026-12-09.
- 2026-12-11: a wave that hits its own 18-minute hard stop counts as a normal end (`.bak_20261211`).
- 2026-12-12: helper `.command` closes its own Terminal window at the end and waits for the Instagram run (`.bak_20261212`). Run of 12 Dec: 5 of 5 waves clean, 18 Easy Applies.
