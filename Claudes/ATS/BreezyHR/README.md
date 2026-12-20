# BreezyHR: Breezy HR jobs (<company>.breezy.hr)
Finds open jobs on Breezy HR career pages, applies to the ones whose title matches `config/search_terms.json` through the guest form (no account), and later enters the 4-digit codes Breezy emails for companies that want the application verified.
Last updated: 2026-12-14.
## What it does
| Step | Script | Time | What |
|---|---|---|---|
| 1 pull | `01_Pull_Jobs/pull_breezy_jobs.py` | 03:00 | company list from the Internet Archive index, then each company's `https://<slug>.breezy.hr/json`; matching open jobs go to `links_pulled.txt` |
| 2 apply | `02_Apply_Jobs/apply_breezy_job.py` | 18:00 | guest form on each job page, live, 165-minute hard stop |
| 3 verify | `03_Verify_Applications/verify_breezy_applications.py` | 5 minutes after the apply run | reads "Complete your application" mails, opens each link, types the code, clicks Submit Responses |
Some Breezy companies keep an application incomplete until the emailed code is entered. Until step 3 has run, those applications are not counted as sent.
## Steps of one application
1. Open the job page and fill name, email, phone, location from `applicant.json`; upload the CV and cover letter.
2. Screening questions: `answers.json` rule, then DeepSeek (`shared/llm_answer.py`), then the option that keeps the application in consideration (user decision 2026-12-08: getting it submitted comes first).
3. Breezy's own EEO radios are answered with the user's answers (2026-12-07).
4. A visible captcha is never solved: the job is skipped. The hidden honeypot field (`hp_*`) is never touched.
5. Without `--live` the script stops before Submit.
## Verify step
- Finds the mails in Gmail (read-only IMAP, same mail credentials file as `shared/otp.py`), last N days.
- Done links are written to `data/verified.jsonl` and never verified twice (47 rows).
- Uses `check_block` / `SiteBlocked` from `shared/human.py`.
## Files
| Path | What |
|---|---|
| `01_Pull_Jobs/pull_breezy_jobs.py` | company list and job pull. Backup `.bak_20261209` |
| `02_Apply_Jobs/apply_breezy_job.py` | the apply flow (539 lines). Backups `.bak_20261209`, `.bak_20261209b`, `.bak_20261209c`, `.bak_20261212` |
| `03_Verify_Applications/verify_breezy_applications.py` | enters the emailed codes |
| `data/apply_results.jsonl` | one row per attempt. 252 rows: 188 live `applied`, 22 live `needs_review`, 29 live `failed`, 10 live `skipped`, 3 dry-run rows |
| `data/companies.txt` | known company slugs, cumulative (4330) |
| `data/companies_read.json` | company -> last time its job list was read (oldest first) |
| `data/pulled_jobs.jsonl` | matching jobs with location (1349) |
| `data/links_pulled.txt` | job URLs for `--links-file`, newest first, applied removed (1191) |
| `data/verified.jsonl` | verified links |
| `data/retry.txt`, `retry2.txt`, `test5.txt` | hand-made URL lists from earlier tests; the schedule does not read them |
| `logs/<yyyymmdd_hhmmss>/run.log` | one folder per apply run, with screenshots (14 folders) |
| `logs/pull_breezy.log` | pull log |
| `/Volumes/Seagate/Launchers/scheduled_breezy.sh` | scheduled run: `pull`, `apply` or `all [max_jobs]`; waits up to 120 minutes for other automations (not for `pull`), else sends a "SKIPPED" alert; exits at once while an Instagram event campaign runs |
| `/Volumes/Seagate/Launchers/logs/scheduled_breezy.log` | launcher log |
| `~/Downloads/Claudes/helper_scripts/breezy_pull_scheduled_daily0300.command`, `breezy_apply_scheduled_daily1800.command` | opened by launchd in Terminal; close their own window |
| `~/Library/LaunchAgents/com.sandeep.ats.breezy.pull.daily0300.plist`, `com.sandeep.ats.breezy.apply.daily1800.plist` | schedule |
Shared code: `shared/human.py` (pacing), `shared/llm_answer.py` (DeepSeek), `shared/otp.py` (Gmail credentials for the verify step). Config in `ATS/config`: `applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md`, `settings.json`. The mail credentials file is gitignored; its values are not written here. The Breezy scripts do not import `shared/guest_answers.py` or `shared/eligibility.py`.
## Usage
Run from `/Volumes/Seagate/Claudes/ATS`. Dry run is the default.
```
python3 BreezyHR/01_Pull_Jobs/pull_breezy_jobs.py --max-pages 40
python3 BreezyHR/01_Pull_Jobs/pull_breezy_jobs.py --skip-crawl --max-companies 250   # only re-read companies already saved
python3 BreezyHR/02_Apply_Jobs/apply_breezy_job.py --job URL                          # dry run: fills, stops before Submit
python3 BreezyHR/02_Apply_Jobs/apply_breezy_job.py --links-file BreezyHR/data/links_pulled.txt --max 60 --live --hard-stop-minutes 165
python3 BreezyHR/03_Verify_Applications/verify_breezy_applications.py --days 3
```
- `pull_breezy_jobs.py`: `--crawls` (Common Crawl indexes, default 0, often 504), `--since-year` (default 2026), `--max-pages` (default 200), `--skip-crawl`, `--max-companies` (default 250).
- `apply_breezy_job.py`: `--job` (repeatable), `--from-links` (`Survey/links_breezy.txt`), `--links-file`, `--max` (default 10), `--live`, `--hard-stop-minutes` (0 = no limit).
- `verify_breezy_applications.py`: `--days` (default 14).
Do not start these while a scheduled run is going: one automation at a time.
## Schedule
| Run | launchd label | Time | Command |
|---|---|---|---|
| pull | `com.sandeep.ats.breezy.pull.daily0300` | 03:00 | `scheduled_breezy.sh pull` |
| apply + verify | `com.sandeep.ats.breezy.apply.daily1800` | 18:00 | `scheduled_breezy.sh apply 60`: apply with a 165-minute hard stop, `sleep 300`, then `verify_breezy_applications.py --days 3` |
- The apply run waits for Twitter, LinkedIn, Naukri, Workday, the ATS pull, the guest ATS runs and ADP (the ADP run at 17:35 has an 80-minute stop).
- The 165-minute stop ends the run by about 20:55, before the 21:00 Instagram run.
- At the end one alert "Breezy run finished: N applied" goes out through `shared/common.notify`.
## Rules it follows
- Human speed (AGENTS.md section 3): `shared/human.py`, values in `ATS/config/settings.json` -> `human_pace`. The pull makes one request at a time, 6-15 s apart, and stops on HTTP 429.
- Jobs already in `apply_results.jsonl` are never sent twice.
- Marketing consent is never ticked; captchas are never solved.
## History
- 2026-12-07: user's EEO answers set (comment in `apply_breezy_job.py`).
- 2026-12-08: first runs (7 rows); user decision: getting the application submitted comes first.
- 2026-12-09: main live batch (113 rows); pull and apply scripts backed up several times the same day; human-speed rule built in; first verify run (13 codes entered, 13:08).
- 2026-12-11: second live batch (76 rows); 28 codes entered.
- 2026-12-12: `apply_breezy_job.py` backed up; scheduled jobs skip while the Karwaan Instagram campaign runs (comment in the launcher).
- 2026-12-13: third live batch (56 rows); 6 codes entered. ResponseHandler treats Breezy "Complete your application" mails as verification and leaves them to step 3; Breezy `/q/` questionnaires are reported to Sandeep, not filled.
## Open
- Breezy `/q/` pre-interview questionnaires are not filled by any script.
- 29 live rows ended `failed` and 22 `needs_review`; the causes were not summed up when this was written.
- No eligibility check before applying: jobs abroad are applied to as before.
- Needs the Seagate disk; the launcher exits with an error if `/Volumes/Seagate/Claudes/ATS/BreezyHR` is missing.
