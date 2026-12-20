# Teamtailor: Teamtailor jobs (<company>.teamtailor.com)
Finds open jobs on Teamtailor career pages and applies to the ones whose title matches `config/search_terms.json` through the guest form on the job page (no account).
Last updated: 2026-12-14.
## What it does
| Step | Script | Time | What |
|---|---|---|---|
| 1 pull | `shared/pull_guest_jobs.py teamtailor` | 01:00 | company names from the Internet Archive index and earlier links (`Survey/*teamtailor*.txt`), then each company's `https://<company>.teamtailor.com/jobs` page; matching open jobs go to `links_pulled.txt` |
| 2 apply | `02_Apply_Jobs/apply_teamtailor_job.py` | 19:45, inside the guest ATS run | guest form on the job page, live |
The pull script is shared with Zoho Recruit and Manatal, so this project has no `01_Pull_Jobs` folder. Closed postings drop out when the page says "no longer open", "position filled" and similar.
## Steps of one application
1. Open the job page. The job location is read from the page's JobPosting data (`job_location_from_page` in `shared/guest_answers.py`) and saved in the result row as `location`; it decides India or abroad answers.
2. Fill the guest form from `applicant.json`; upload the CV and cover letter.
3. Screening questions through `shared/guest_answers.py`: rule in `answers.json`, then DeepSeek, then the option that keeps the application in consideration.
4. Some forms keep the personal fields locked until the screening questions are answered (2026-12-11), so the questions are answered first.
5. A visible captcha is never solved. Marketing consent is never ticked.
6. A job without an application form (closed or external apply) ends as `skipped`. Without `--live` the script stops before Submit.
## Files
| Path | What |
|---|---|
| `02_Apply_Jobs/apply_teamtailor_job.py` | the apply flow (293 lines). Backups `.bak_20261209`, `.bak_20261211`, `.bak_20261212` |
| `data/apply_results.jsonl` | one row per attempt. 34 rows: 2 live `applied`, 1 live `unconfirmed`, 1 live `needs_review`, 2 live `failed`, 7 live `skipped`, 21 dry-run rows |
| `data/companies.txt` | known company names (9) |
| `data/companies_read.json` | company -> last time its job page was read |
| `data/pulled_jobs.jsonl` | matching jobs (14) |
| `data/links_pulled.txt` | job URLs for `--links-file`, applied removed (9) |
| `data/checked_urls.json` | URLs already checked (empty when this was written) |
| `logs/<yyyymmdd_hhmmss>/run.log` | one folder per apply run, with screenshots (12 folders) |
| `/Volumes/Seagate/Launchers/scheduled_guest_ats.sh` | scheduled run for Phenom, Teamtailor, Manatal and Zoho: `pull` or `apply [minutes]`; waits up to 60 minutes for other automations (apply only), exits at once while an Instagram event campaign runs |
| `/Volumes/Seagate/Launchers/logs/scheduled_guest_ats.log` | launcher log |
| `~/Downloads/Claudes/helper_scripts/guest_ats_pull_scheduled_daily0100.command`, `guest_ats_apply_scheduled_daily1945.command` | opened by launchd in Terminal; close their own window |
| `~/Library/LaunchAgents/com.sandeep.ats.guest.pull.daily0100.plist`, `com.sandeep.ats.guest.apply.daily1945.plist` | schedule |
Shared code: `shared/pull_guest_jobs.py` (pull), `shared/guest_answers.py` (answers, `title_ok`, `job_location_from_page`), `shared/human.py` (pacing, block pause), `shared/llm_answer.py` (DeepSeek). Config in `ATS/config`: `applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md`, `settings.json`.
## Usage
Run from `/Volumes/Seagate/Claudes/ATS`. Dry run is the default.
```
python3 shared/pull_guest_jobs.py teamtailor --max-companies 150
python3 Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --job URL                     # dry run: fills, stops before Submit
python3 Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --links-file Teamtailor/data/links_pulled.txt --max 10 --live --hard-stop-minutes 30
python3 Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --from-links --max 10 --live  # Survey/links_teamtailor.txt
```
- `pull_guest_jobs.py`: first argument `teamtailor` (also `zoho`, `manatal`, `greenhouse`, `lever`), `--since-year` (default: this year), `--max-pages` (archive pages of 5000 URLs, default 20), `--max-companies` (default 150).
- `apply_teamtailor_job.py`: `--job` (repeatable), `--from-links`, `--links-file`, `--hard-stop-minutes` (0 = no limit), `--max` (default 10), `--live`.
Do not start these while a scheduled run is going: one automation at a time.
## Schedule
| Run | launchd label | Time | Command |
|---|---|---|---|
| pull | `com.sandeep.ats.guest.pull.daily0100` | 01:00 | `scheduled_guest_ats.sh pull 45`: Teamtailor, Manatal, Zoho (150 companies each, 30 s apart), then Phenom |
| apply | `com.sandeep.ats.guest.apply.daily1945` | 19:45 | `scheduled_guest_ats.sh apply 75`: Phenom, Teamtailor, Manatal, Zoho; 75 minutes in total, each ATS gets half of the time that is left |
- Apply waits for Instagram, LinkedIn, Naukri, Workday, ADP, Breezy and job-portal runs.
- At the end one alert "Guest ATS finished: N applied" goes out through `shared/common.notify`.
## Rules it follows
- Human speed (AGENTS.md section 3): `shared/human.py`, values in `ATS/config/settings.json` -> `human_pace`. The pull reads one company page at a time, 6-15 s apart.
- HTTP 429 or a block page stops the run for 45 minutes. No workaround.
- Jobs already in `apply_results.jsonl` are never sent twice.
## History
- 2026-12-08: first dry runs (5 rows).
- 2026-12-09: apply script backed up.
- 2026-12-11: fix for forms that lock the personal fields until the screening questions are answered; dry runs (17 rows).
- 2026-12-12: first live applications (12 rows: 2 applied, 1 unconfirmed, 2 failed, 7 skipped); apply script backed up.
- Job location is read from the JobPosting data (`job_location_from_page`, shared with Manatal); the date of that change was not found.
## Open
- Only 9 companies are known, so few jobs are found. The Internet Archive index was not always reachable when the pull ran.
- Two live jobs failed with `Locator.fill: Timeout 15000ms exceeded`; not looked at again.
- One live job ended `unconfirmed` (no confirmation page was seen).
- No eligibility check before applying: jobs abroad are applied to as before.
- Needs the Seagate disk; the launcher exits with an error if `/Volumes/Seagate/Claudes/ATS` is missing.
