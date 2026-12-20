# Workday ATS Apply — tooling

> Moved to `ATS\Workday\` on 2026-12-07. Shared files stay one level up in `ATS\`: `config\`, `CV\`, `data\`, `shared\`, `email_config729.json`. The launchers still run from the ATS root, so `config\...` and `data\...` below mean `ATS\config\...` and `ATS\data\...`. Logs, archive, downloaded and saved `Workday-Search*.html` pages now live in `ATS\Workday\`.

Finds companies that use **Workday** (via Google search, not LinkedIn), lists their open jobs, and applies.
Same layout as `Linkedin_List_i_n_Google_Search`: numbered script folders, a `RUN_*.bat` launcher each, `shared/common.py`, SQLite in `data/`.

Proven: Adobe (guest apply, no captcha) submitted end to end on 2026-12-05. See `ATS_Research_Handoff_2026-12-05.md` for earlier vendor research.

## Folder map

| Folder | Launcher | What it does |
| --- | --- | --- |
| `00_Pull_New_Jobs\` | `RUN_Pull_New_Jobs.bat` (Windows) / `Pull_New_Jobs.command` (Mac) | Pulls newly posted jobs from **all** companies, existing and new. Applies to nothing. See "Getting more jobs" |
| `00_Run_Full_Pipeline\` | `RUN_00_..._LIVE.bat` (applies) / `TEST_ONLY_Dry_Run_Nothing_Is_Submitted.bat` | Runs 02 + 03 in one go and writes a run report |
| `01_Generate_Workday_Searches\` | `RUN_01_...Dashboard.bat` / `RUN_01B_Search_In_Brave...bat` | 01: builds `workday_searches.html` (Google queries, new ones only) and opens it in Edge. 01B: runs the searches in Brave and saves the result pages (also used by the pull launcher) |
| `02_Import_Workday_Sites_From_Google_HTML\` | `RUN_02_...HTML_Files.bat` | Parses saved `Workday-Search*.html` pages, stores sites + jobs, then lists each site's open jobs via Workday's public API (`--expand`) |
| `03_Apply_Workday_Jobs\` | `RUN_03_..._DRY_RUN.bat` / `_LIVE.bat` | Applies to pending jobs (limits from `settings.json`: 40 per run, 10 per company). Dry-run stops before registration and Submit |

## One-shot pipeline (normal use)

`00_Run_Full_Pipeline\RUN_00_Import_Saved_Pages_Then_Apply_LIVE.bat` (applies; a rehearsal is `TEST_ONLY_Dry_Run_Nothing_Is_Submitted.bat`):

1. Imports every `Workday-Search*.html` (SingleFile export) and lists each new company's open jobs.
2. Applies to eligible pending jobs: new companies first, at most `per_site_per_run` (10) per company and `max_per_run` (40) in total per run (`config\settings.json`). The per-company limit counts per run, not in total: the next run can apply to 10 more at the same company.
   Override for one run: `RUN_00_..._LIVE.bat --max 241 --per-site 10` (settings.json is not changed).
   Eligible = title matches `apply_title_keywords` and not `apply_title_exclude` (`config\search_terms.json`). Location is not a filter; abroad postings are skipped only when they legally exclude a non-citizen.
   Most listed jobs are not eligible (engineering, sales, finance...): on 2026-12-07, 413 of 4,956 pending jobs were.
3. Writes `data\reports\pipeline_latest.html`: applied / needs_review (with the reason) / failed, plus screenshots per job in `logs\jobs\<time>_<company>\`.

Each needs_review or failed line is the next thing to teach the script (a new question goes into `config\answers.json`; a new widget or layout needs a code change).

## Getting more jobs (run about once a week)

`00_Pull_New_Jobs\RUN_Pull_New_Jobs.bat` (Mac: `Pull_New_Jobs.command`). Nothing is applied; afterwards run the pipeline.

1. Asks Y/N: search for **new companies** in Brave (opens a browser; a captcha stops only this step).
2. Imports any saved result pages, then asks **every known company** for its open jobs via Workday's public API
   (`import_workday_sites.py --expand-all`, no browser). Jobs already in the database are not added twice and keep their status.
3. Prints new companies, new jobs, and new jobs you can apply to.

Command line: `python Workday/00_Pull_New_Jobs/pull_new_jobs.py [--no-search]`.
The pipeline on its own only lists jobs for **newly added** companies (`--expand`); new postings at existing companies arrive only through this pull.
Measured 2026-12-07: about 287 eligible postings were posted in the last 7 days at the 87 usable companies, so a weekly pull keeps the queue filled.

## Step-by-step workflow

1. Run **01** → open each card in Google → `Ctrl+S` each results page as `Workday-Search (n).html` in this folder.
2. Run **02** → sites and jobs land in `data/ats_workday.db` (HTML moves to `archive\Workday_Search_HTML\`).
3. Run **03 DRY RUN** → walks the forms, stops at Review. Check `logs\wd3_*.png`.
4. Run **03 LIVE** → registers if needed and submits.

Direct import without Google: `python 02_...\import_workday_sites.py --urls <job url> --expand`.

## Registration and credentials

- One user id (`jainsandeep729@gmail.com`) and **one password** are used on every ATS site.
- Created once and saved in `data\ats_credentials.json` together with a per-site list (`sites[]`: host, tenant, site, user id, password, status).
- Password rules (strict, so it works on the most demanding tenants): at least 12 characters, upper + lower + digit + special, no adjacent repeats, no sequential runs (123, abc), no repeated sequences. Pattern: `San` + 3 digits + 2 specials + 5 vowels (e.g. `San246@#aeiou`).
- Verification emails are read from Gmail over IMAP using `email_config729.json`.
- `data\ats_credentials.json` holds the password in plain text and is gitignored. Do not commit or share it.

## Never stalls on one employer

- Each job runs in its own process. If it does not finish within `job_timeout_seconds` (300 s), it is killed, marked stuck, and the run moves on.
- Every abandoned application (stuck / needs_review / failed) is logged per employer in `data\stuck_employers.json`, with step, reason and screenshot folder. The report lists them under "Stuck employers".
- After `stuck_park_after` (3) incidents the employer is **parked** and skipped. After fixing its case: `python 03_Apply_Workday_Jobs\apply_workday_jobs.py --unpark <tenant>`.
- Feasibility mode (`fallback_answers: true`): unknown required questions get a neutral default; every guess is listed in the report as GUESSED.

## Rules the apply script follows

- Captcha is never solved. The site is marked `captcha` and skipped.
- A required question not covered by `config\answers.json` stops the job as `needs_review`, unless `fallback_answers` is `true` in `settings.json` (currently true): then it gets a neutral default, marked GUESSED in the report.
- `--live` refuses to run while `address_line1` or `postal_code` is blank in `config\applicant.json`.
- Statuses in `workday_jobs`: `pending`, `applied`, `needs_review`, `skipped`, `failed`.

## Config (`config\`)

| File | Purpose |
| --- | --- |
| `applicant.json` | Your details, latest job, education (gitignored) |
| `answers.json` | Answers to application questions (review: these are commitments in your name) |
| `search_terms.json` | Titles, locations, recency for Script 1; location filter for Script 2 |
| `settings.json` | Browser, jobs per run, API paging |

## Requirements

Python 3 with `playwright` (Chrome installed; Firefox via `python -m playwright install firefox`), Gmail app-password JSON in the project root, CV in `CV\`.

## Running on the Mac (moved 2026-12-07)

The `ATS` folder is self-contained: everything it used from the parent `Claudes` folder is copied into `ATS\shared\`
(`nvidia_llm.py`, `nvidia_keys\`, `keysai\deepseek_key.json`). Nothing outside `ATS` is needed.
Mac zip: `ATS_for_Mac_2026-12-07.zip` (old screenshots in `Workday\logs` left out; new runs write there).

Setup once:
1. Unzip anywhere, for example `~/ATS`.
2. `python3 -m pip install playwright requests python-docx openai httpx`, then install Google Chrome
   (the apply step uses Chrome). Brave is needed only for the "search for new companies" step.
3. Keep the zip and folder private: they contain the Gmail app password, the ATS password and API keys.

What works on the Mac as is:
- `00_Pull_New_Jobs/Pull_New_Jobs.command` (double-click; if macOS refuses, run `chmod +x Pull_New_Jobs.command` once).
- Every Python script, run with `python3` from the `ATS` folder, for example
  `python3 Workday/00_Run_Full_Pipeline/run_full_pipeline.py --max 40` (add `--dry-run` for a rehearsal).
- The Brave search step finds Brave in `/Applications`.

What still needs a Mac version:
- All other launchers are Windows `.bat` files: make `.command` files like `Pull_New_Jobs.command`, or run the Python commands above.
- `01_.../generate_workday_searches.py` looks for Firefox, Edge and Chrome only under `C:\Program Files\...`
  (the Google dashboard step). The Brave step (01B) and the pull launcher do not use it.
- `data/brave_profile` is a Windows Brave profile; Brave on the Mac may start fresh (cookies do not carry over).

Weekly routine: run the pull, then the pipeline.
