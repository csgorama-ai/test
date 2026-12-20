# Phenom: Phenom career sites (careers.<company>.com)
Finds open jobs on Phenom career sites, applies to the ones whose title matches `config/search_terms.json` through the guest apply form (no account), and lists jobs whose Apply leaves Phenom for another system.
Last updated: 2026-12-14.
## What it does
| Step | Script | Time | What |
|---|---|---|---|
| 1 pull | `01_Pull_Jobs/pull_phenom_jobs.py` | 01:00 | for each company in `config/companies.txt` and each title in `search_terms.json`, reads one search-results page; the results sit in the page as JSON (`phApp.ddo.eagerLoadRefineSearch`) |
| 2 apply | `02_Apply_Jobs/apply_phenom_job.py` | 19:45 | guest apply form, one page or several steps, live |
Phenom has no public job API. A host is checked once for a Phenom page (tries `/in/en`, `/global/en`, `/us/en`) and the result is kept in `data/companies.json`.
## Steps of one application
1. Open `careers.<company>.com/<cc>/en/apply?jobSeqNo=...`.
2. Every step is filled the same way: identity from `applicant.json`, CV upload, screening questions through `shared/guest_answers.py` (rule in `answers.json`, then DeepSeek, then the option that keeps the application in consideration).
3. Next / Continue until the last step; Submit is clicked only with `--live`.
4. A visible captcha, or a challenge from an invisible one, is never solved. Marketing, WhatsApp and talent-community opt-ins are never ticked.
5. Screenshots are skipped for hosts in `data/noshot_hosts.json` (a screenshot crashed Chrome there). The script adds a host to the file itself when that happens. Setting `PHENOM_NOSHOT` turns screenshots off everywhere.
## Files
| Path | What |
|---|---|
| `01_Pull_Jobs/pull_phenom_jobs.py` | job pull |
| `02_Apply_Jobs/apply_phenom_job.py` | the apply flow (624 lines) |
| `config/companies.txt` | one host per line, `#` = comment (52 lines) |
| `data/companies.json` | result of the Phenom check per host |
| `data/pulled_jobs.jsonl` | title, company, location, URLs, checked time (178) |
| `data/links_pulled.txt` | guest apply URLs of open matching jobs, applied removed (70) |
| `data/external_apply.txt` | jobs whose Apply leaves Phenom (`externalApply`, for example Workday) (9) |
| `data/apply_results.jsonl` | one row per attempt. 49 rows: 11 live `applied`, 38 dry-run rows (23 `needs_review`, 9 `failed`, 6 `dry_run_ok`) |
| `data/noshot_hosts.json` | hosts without screenshots: `careers.conduent.com`, `careers.lilly.com`, `jobs.thermofisher.com` |
| `data/pull_20261212.log` | log of the first pull |
| `logs/<yyyymmdd_hhmmss>/run.log` | one folder per apply run, with screenshots (30 folders; `explore_20261212_010329` is the first exploration) |
| `/Volumes/Seagate/Launchers/scheduled_guest_ats.sh` | scheduled run for Phenom, Teamtailor, Manatal and Zoho: `pull` or `apply [minutes]`; waits up to 60 minutes for other automations (apply only), exits at once while an Instagram event campaign runs |
| `/Volumes/Seagate/Launchers/logs/scheduled_guest_ats.log` | launcher log |
| `~/Downloads/Claudes/helper_scripts/guest_ats_pull_scheduled_daily0100.command`, `guest_ats_apply_scheduled_daily1945.command` | opened by launchd in Terminal; close their own window |
| `~/Library/LaunchAgents/com.sandeep.ats.guest.pull.daily0100.plist`, `com.sandeep.ats.guest.apply.daily1945.plist` | schedule |
Shared code: `shared/guest_answers.py` (answers, `title_ok`), `shared/human.py` (pacing, block pause), `shared/llm_answer.py` (DeepSeek). Config in `ATS/config`: `applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md`, `settings.json`.
## Usage
Run from `/Volumes/Seagate/Claudes/ATS`. Dry run is the default.
```
python3 Phenom/01_Pull_Jobs/pull_phenom_jobs.py --max-companies 60 --pages 1
python3 Phenom/02_Apply_Jobs/apply_phenom_job.py --job APPLY_URL                    # dry run: fills every step, stops before the final Submit
python3 Phenom/02_Apply_Jobs/apply_phenom_job.py --links-file Phenom/data/links_pulled.txt --max 10 --live --hard-stop-minutes 45
```
- `pull_phenom_jobs.py`: `--max-companies` (default 60), `--pages` (result pages of 10 jobs per search title, default 1).
- `apply_phenom_job.py`: `--job` (repeatable, apply URL or job page URL), `--links-file`, `--hard-stop-minutes` (0 = no limit), `--max` (default 10), `--live`.
Do not start these while a scheduled run is going: one automation at a time.
## Schedule
| Run | launchd label | Time | Command |
|---|---|---|---|
| pull | `com.sandeep.ats.guest.pull.daily0100` | 01:00 | `scheduled_guest_ats.sh pull 45`: Teamtailor, Manatal, Zoho, then Phenom (`--max-companies 60`) |
| apply | `com.sandeep.ats.guest.apply.daily1945` | 19:45 | `scheduled_guest_ats.sh apply 75`: Phenom first, then Teamtailor, Manatal, Zoho, 75 minutes in total |
- Phenom is first in the apply list. Each ATS gets half of the time that is left (the last one gets the rest), and a run is killed when the 75 minutes are used.
- Apply waits for Instagram, LinkedIn, Naukri, Workday, ADP, Breezy and job-portal runs.
- At the end one alert "Guest ATS finished: N applied" goes out through `shared/common.notify`.
## Rules it follows
- Human speed (AGENTS.md section 3): `shared/human.py`, values in `ATS/config/settings.json` -> `human_pace`. The pull makes one plain HTTP request at a time, 6-15 s apart.
- HTTP 429 or a block page stops that site for 45 minutes (`SiteBlocked`, state in `ATS/data/site_blocks.json`). No workaround.
- Jobs already in `apply_results.jsonl` are never sent twice.
## History
- 2026-12-12: built and tested in one day: exploration run (01:03), pull, dry runs on many hosts, first live applications (11 applied); apply list in `scheduled_guest_ats.sh` set to Phenom first ("Phenom live-tested 2026-12-12"); hosts where a screenshot crashed Chrome saved in `noshot_hosts.json`.
- 2026-12-11: Greenhouse and Lever left out of the guest runs because of captchas.
## Open
- Jobs with an external Apply (`data/external_apply.txt`) are only listed; no script applies to them.
- 23 dry-run rows ended `needs_review` and 9 `failed`; they were not looked at again after the first live rows.
- No eligibility check before applying: jobs abroad are applied to as before.
- Needs the Seagate disk; the launcher exits with an error if `/Volumes/Seagate/Claudes/ATS` is missing.
