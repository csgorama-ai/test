# Manatal: Manatal career pages (<company>.careers-page.com)
Finds open jobs on Manatal career pages and applies to the ones whose title matches `config/search_terms.json` through the guest form (no account).
Last updated: 2026-12-14.
## What it does
| Step | Script | Time | What |
|---|---|---|---|
| 1 pull | `shared/pull_guest_jobs.py manatal` | 01:00 | company names from the Internet Archive index and earlier links, then each company's `https://<company>.careers-page.com/` page; matching open jobs go to `links_pulled.txt` |
| 2 apply | `02_Apply_Jobs/apply_manatal_job.py` | 19:45, inside the guest ATS run | guest form, live |
The pull script is shared with Teamtailor and Zoho Recruit, so this project has no `01_Pull_Jobs` folder.
## Steps of one application
1. Open the job page. The job location is read from the page's JobPosting data (`job_location_from_page` in `shared/guest_answers.py`) and saved in the result row as `location`.
2. The form sits inside web components (shadow DOM); Playwright locators reach into it. Fill it from `applicant.json`, upload the CV.
3. Screening questions through `shared/guest_answers.py`: rule in `answers.json`, then DeepSeek, then the option that keeps the application in consideration.
4. Tick the terms box. Marketing boxes are never ticked. A visible captcha is never solved.
5. Click "Apply now" only with `--live`. A page with "thank you", "application sent / submitted / received" or "successfully applied" counts as confirmed.
## Files
| Path | What |
|---|---|
| `02_Apply_Jobs/apply_manatal_job.py` | the apply flow (261 lines). Backup `.bak_20261212` |
| `data/apply_results.jsonl` | one row per attempt. Empty when this was written (last modified 2026-12-11 14:21, after the dry runs) |
| `data/companies.txt` | known companies: `gbc`, `gemgem`, `primestaff`, `site4placements`, `xfactortalent` |
| `data/companies_read.json` | company -> last read time (all five at 2026-12-13 01:03) |
| `data/pulled_jobs.jsonl`, `data/links_pulled.txt` | empty: no open job matched the title filter at that read |
| `logs/<yyyymmdd_hhmmss>/run.log` | one folder per run, with screenshots (6 folders, all dry runs of 2026-12-11) |
| `/Volumes/Seagate/Launchers/scheduled_guest_ats.sh` | scheduled run for Phenom, Teamtailor, Manatal and Zoho: `pull` or `apply [minutes]`; waits up to 60 minutes for other automations (apply only), exits at once while an Instagram event campaign runs |
| `/Volumes/Seagate/Launchers/logs/scheduled_guest_ats.log` | launcher log |
| `~/Downloads/Claudes/helper_scripts/guest_ats_pull_scheduled_daily0100.command`, `guest_ats_apply_scheduled_daily1945.command` | opened by launchd in Terminal; close their own window |
| `~/Library/LaunchAgents/com.sandeep.ats.guest.pull.daily0100.plist`, `com.sandeep.ats.guest.apply.daily1945.plist` | schedule |
Shared code: `shared/pull_guest_jobs.py` (pull), `shared/guest_answers.py` (answers, `title_ok`, `job_location_from_page`), `shared/human.py` (pacing, block pause), `shared/llm_answer.py` (DeepSeek). Config in `ATS/config`: `applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md`, `settings.json`.
## Usage
Run from `/Volumes/Seagate/Claudes/ATS`. Dry run is the default: the form is filled and "Apply now" is not clicked.
```
python3 shared/pull_guest_jobs.py manatal --max-companies 150
python3 Manatal/02_Apply_Jobs/apply_manatal_job.py --job URL
python3 Manatal/02_Apply_Jobs/apply_manatal_job.py --links-file Manatal/data/links_pulled.txt --max 10 --live --hard-stop-minutes 30
```
- `pull_guest_jobs.py`: first argument `manatal` (also `teamtailor`, `zoho`, `greenhouse`, `lever`), `--since-year` (default: this year), `--max-pages` (archive pages of 5000 URLs, default 20), `--max-companies` (default 150).
- `apply_manatal_job.py`: `--job` (repeatable), `--links-file`, `--max` (default 10), `--live`, `--hard-stop-minutes` (0 = no limit).
Do not start these while a scheduled run is going: one automation at a time.
## Schedule
| Run | launchd label | Time | Command |
|---|---|---|---|
| pull | `com.sandeep.ats.guest.pull.daily0100` | 01:00 | `scheduled_guest_ats.sh pull 45`: Teamtailor, Manatal, Zoho (150 companies each, 30 s apart), then Phenom |
| apply | `com.sandeep.ats.guest.apply.daily1945` | 19:45 | `scheduled_guest_ats.sh apply 75`: Phenom, Teamtailor, Manatal, Zoho; 75 minutes in total, each ATS gets half of the time that is left |
- An ATS whose `links_pulled.txt` is empty is skipped ("no pulled links"), so Manatal takes no time while its list is empty.
- At the end one alert "Guest ATS finished: N applied" goes out through `shared/common.notify`.
## Rules it follows
- Human speed (AGENTS.md section 3): `shared/human.py`, values in `ATS/config/settings.json` -> `human_pace`. The pull reads one company page at a time, 6-15 s apart.
- HTTP 429 or a block page stops the run for 45 minutes. No workaround.
- Jobs already in `apply_results.jsonl` are never sent twice.
## History
- 2026-12-11: built; six dry runs (14:13 to 14:21); the last one, on `primestaff`, filled the form and stopped before "Apply now" (`dry_run_ok`).
- 2026-12-12: apply script backed up (`.bak_20261212`). Job location is read from the JobPosting data (`job_location_from_page`); the date of that change was not found.
- 2026-12-13: pull at 01:03 read all five companies and found no matching open job.
## Open
- No live application has been made yet. The form was only tested as a dry run.
- Only five companies are known and none has a matching open job, so the apply run has nothing to do.
- No eligibility check before applying: jobs abroad would be applied to.
- Needs the Seagate disk; the launcher exits with an error if `/Volumes/Seagate/Claudes/ATS` is missing.
