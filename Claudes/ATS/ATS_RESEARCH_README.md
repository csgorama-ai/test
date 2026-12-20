# ATS automation research: where we are (updated 2026-12-07 06:00)

Read this first when resuming. It covers every ATS tried so far, what works, what is blocked, and how to restart.

**Folder layout:** everything lives in `ATS\`. Shared by every ATS: `config\` (applicant, answers, search terms, settings), `CV\`, `data\` (Workday DB + `ats_credentials.json`), `shared\common.py`, `email_config729.json`. One subfolder per ATS: `Workday\` (pipeline steps 00-03, logs, archive, downloaded, saved search pages), `OracleRecruiting\`, `SuccessFactors\`, `ZohoRecruit\`, `Workable\`, `SmartRecruiters\`, and the captcha write-ups `Darwinbox\`, `iCIMS\`, `Keka\`, `Eightfold\`. `Survey\` = the generic probe tools used for the coverage checklist (`check_paths.py` verifies every project still finds the shared files).
Older details (Greenhouse, Lever, Ashby, BambooHR, Jobvite, first Workday trials): `ATS_Research_Handoff_2026-12-05.md`.

## Ground rules (apply to every ATS)

- **Captchas are never solved or bypassed.** A visible captcha = the ATS (or that company) is skipped.
- Real identity only: `jainsandeep729@gmail.com`, details from `config\applicant.json`, answers from `config\answers.json`, CV `CV\Sandeep_CV.docx`.
- One user id + one password for every ATS: `data\ats_credentials.json` (gitignored; every site account is listed under `sites[]`).
- Email codes / links are read from Gmail over IMAP with `email_config729.json` (gitignored).
- Every script does a **dry run by default**; a real submit needs `--live` (or the `RUN_..._LIVE.bat` launcher + typing YES).
- Scripts refuse to submit while a required field is empty or a question has no rule in `answers.json` (status `needs_review`).

## Status by ATS

| ATS | Folder | Captcha? | Status |
| --- | --- | --- | --- |
| **Workday** | `ATS\` (this folder) | none seen | **Working pipeline.** Google/Brave search -> import -> apply. Proven submits (e.g. Adobe). See `README.md`. |
| **Oracle Recruiting Cloud** | `OracleRecruiting\` | per company: none at Oracle, **hCaptcha at JPMorgan** | **1 application submitted & confirmed**: Oracle job 348190 Principal Technical Program Manager, India ("Applied on 07/12/2026"). Guest apply + emailed 6-digit code automated. **Parked** (low job volume; user decision): other Oracle jobs require a numeric GPA on each Education entry (profile has "First Class"); not guessed. |
| **SAP SuccessFactors** | `SuccessFactors\` | none | **Works up to Apply** on careers.sap.com: registration, privacy "Acknowledge", emailed passcode, sign-in, resume upload, all SAP questions. Dry run = `dry_run_ok`. Not submitted: no relevant SAP India role. Account exists (recorded in `ats_credentials.json`). |
| SmartRecruiters | `SmartRecruiters\` | **DataDome slider** on the apply form (Chrome + Firefox) | Blocked. Job discovery via the public Posting API works (`01_Discover_Jobs`). |
| Darwinbox | `Darwinbox\` | **Cloudflare Turnstile** on candidate sign-in (all tenants) | Blocked. |
| iCIMS | `iCIMS\` | **hCaptcha puzzle** after the email step | Blocked. |
| Keka Hire | `Keka\` | **required image "Captcha" field** on the guest form | Blocked. |
| **Zoho Recruit** | `ZohoRecruit\` | per company: captcha field at 1 of 4 companies | **Working.** 13-job test: no captcha on 8 of 12 forms. **2 applications submitted & confirmed** (Oxiliry: Offshore Delivery Manager, Software Project Manager), no captcha / email check at Submit. Script `02_Apply_Jobs\apply_zoho_job.py`. Needs more companies to find matching roles. |
| Greenhouse | (2026-12-05 handoff) | invisible reCAPTCHA + emailed security code | Blocked / unreliable. |
| Lever | (handoff) | hCaptcha | Blocked. |
| Ashby | (handoff) | reCAPTCHA | Blocked. |
| BambooHR | (handoff) | visible reCAPTCHA | Blocked. |
| Jobvite | (handoff) | none seen | Incomplete (dead boards, consent gate). |

## State left behind (things that exist in your name)

- **Oracle (eeho.fa.us2.oraclecloud.com, site CX_45001)** candidate profile:
  - Experience: 6 correct entries (Unique Schools, Acclime, CLAN Learning, Launchship, IBM India, CSG Systems); garbled imported entries deleted.
  - Education: MBA, Indian Institute of Management (major Business Administration); BT, Indian Institute of Technology (major "Engineering", not stated in the CV). PMP entry removed from Education.
  - Skills: auto-extracted from the CV, some odd ("Wireless Local Loop"). **Review when convenient.**
  - Application: job 348190, status New.
- **SAP SuccessFactors (career5.successfactors.eu, company SAP)** account with the shared password; CV attached to the profile; no application.
- Workday pipeline (`00_Run_Full_Pipeline`) was **stopped manually** on 2026-12-07 ~02:10 for the Oracle tests. Restart it when needed.

## How to resume

| Task | Command / launcher |
| --- | --- |
| Oracle dry run / live | `OracleRecruiting\02_Apply_Jobs\TEST_ONLY_Dry_Run_Oracle_Job.bat` / `RUN_Apply_Oracle_Job_LIVE.bat` (paste a job URL) |
| Oracle education fixes | `python OracleRecruiting\02_Apply_Jobs\fix_education.py <job url>` |
| SuccessFactors dry run / live | `SuccessFactors\02_Apply_Jobs\TEST_ONLY_Dry_Run_SuccessFactors_Job.bat` / `RUN_Apply_SuccessFactors_Job_LIVE.bat` |
| SmartRecruiters job list | `python SmartRecruiters\01_Discover_Jobs\discover_jobs.py` |
| Probe a new site for captcha | `Keka\_probe\probe_keka.py`, `iCIMS\_probe\probe_icims.py`, `Darwinbox\_probe\probe_db.py` (open job, click Apply, report captcha; never submit) |

Run logs and screenshots: `<project>\logs\<yyyymmdd_hhmmss>\` (gitignored). Results: `<project>\data\apply_results.jsonl`.

## Environment notes

- Browser: Playwright with installed **Chrome** (`channel="chrome"`); Edge (`channel="msedge"`) also works. Headless gets bot-challenged more often; scripts run headed.
- **Playwright Firefox on this PC crashes every page** unless the content sandbox is off (`MOZ_DISABLE_CONTENT_SANDBOX=1`, pref `security.sandbox.content.level=0`). The Workday script's Firefox option/fallback needs that fix before use.
- Python 3.14, Playwright 1.58.

## Lessons that apply to any new ATS

1. Probe first: open a job, click Apply, check for captcha frames (recaptcha bframe, hcaptcha, Cloudflare turnstile, DataDome `captcha-delivery`) and required "captcha" fields. Only then build anything.
2. Never use "import profile from resume / LinkedIn" buttons: they create garbage profile entries. Upload the CV only in the resume field.
3. Wait for "saving / submitting" overlays to finish before closing the browser.
4. Picklists often list "No Selection" / "Select an option" first: never accept it as an answer.
5. Captcha can be a per-company setting (Oracle: none at Oracle, hCaptcha at JPMorgan), so re-probe each new company.

## Coverage checklist (list from `LinkedIn-Post (2026-12-07 7：11：31 am).html`)

Legend: **WORKS** = applications submitted; **UP TO APPLY** = full dry run, not submitted; **BLOCKED** = captcha; **PAUSED** = partly tested; blank = not tested yet.

| Group | Platform | Status |
| --- | --- | --- |
| Global enterprise | Workday Recruiting | **WORKS** (pipeline in this folder) |
| | Greenhouse | BLOCKED (invisible reCAPTCHA + security code; 2026-12-05) |
| | Lever | BLOCKED (hCaptcha) |
| | iCIMS | BLOCKED (hCaptcha puzzle; 1 company tested) |
| | SmartRecruiters | BLOCKED (DataDome slider) |
| | SAP SuccessFactors | **EXCLUDED** (tested on the Windows PC and excluded there; user, 2026-12-12). Not scheduled. |
| | Oracle Recruiting Cloud | **WORKS** (1 applied; hCaptcha at JPMorgan; parked) |
| | Ashby | BLOCKED (reCAPTCHA) |
| | Jobvite | PAUSED (dead boards / consent gate) |
| | Avature | ACCOUNT (10 jobs, Bloomberg/Synopsys: apply goes to account login; no captcha on login page) |
| | Eightfold AI | INVISIBLE CAPTCHA (10/10 jobs, PayPal/Micron/Vodafone: guest form + invisible reCAPTCHA; submit unverified) |
| | Phenom | **WORKS** (2026-12-12: 1 applied live at Cisco, confirmation email received; dry runs reach Submit at Godrej, Mastercard, Thermo Fisher, Conduent, Phenom; Lilly requires marketing-email consent = not ticked; Philips/State Street apply on Workday. `Phenom/`, scheduled with the guest ATS runs 01:00 pull / 19:45 apply) |
| SME / agencies | Zoho Recruit | **WORKS** (2 applied; captcha at 1 of 4 companies) |
| | Workable | BLOCKED AT SUBMIT (form clean on 10/10, but live Submit shows Cloudflare Turnstile; nothing sent) |
| | JazzHR | BLOCKED (visible reCAPTCHA checkbox, 4/4 jobs) |
| | Breezy HR | **GUEST FORM, NO CAPTCHA** (13/14 jobs, 6 companies) |
| | Recruitee | CAPTCHA AT SUBMIT likely (own captcha frames on 8/8 forms; 2 had no Apply) |
| | Teamtailor | **GUEST FORM, NO CAPTCHA** (8/10 jobs, 3 companies; form inline on job page) |
| | Bullhorn | no public job boards found by search |
| | CEIPAL | no public job boards found by search |
| | Manatal | **GUEST FORM, NO CAPTCHA** (screenshots of 10 jobs, 4 boards; field counter needs a fix) |
| | Recruit CRM | no public job boards found by search |
| India | Naukri RMS | no public job boards found by search |
| | Keka Hire | BLOCKED (required image captcha; 1 company tested) |
| | Darwinbox | BLOCKED (Cloudflare Turnstile on sign-in, all tenants) |
| | Zappyhire | no public job boards found by search |
| | iSmartRecruit | not searched (agency tool) |
| | greytHR Recruit | no public job boards found by search |
| | TurboHire | no public job boards found by search |
| | HROne | no public job boards found by search |

Rule: an ATS is called working only after ~10 jobs (several companies) pass without captcha.

Survey tooling: `Survey\probe_any.py <ats> <job urls...>` (opens job, clicks Apply, reports captcha / login / form; never fills or submits), `collect_links.py` (collect job URLs from listing pages). Results: `Survey\results.jsonl`, screenshots `Survey\shots\`.

**Next to build (guest form, no captcha seen):** 1. Phenom (large employers: Mastercard, Godrej), 2. Breezy HR, 3. Teamtailor, 4. Manatal. A clean form is not proof: Workable passed the form test and then showed Cloudflare Turnstile at Submit. Do one live submit per ATS before building more. Then try one submit each on Eightfold and Recruitee to see whether their invisible captcha blocks.
