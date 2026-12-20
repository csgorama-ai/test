# ATS/shared: helpers used by every ATS project
Python modules that all the ATS projects import (`from shared.human import ...`, `from shared import common as C`):
human-speed pacing, Gmail codes, the DeepSeek answer helper, the answer rules for guest forms, the job eligibility check,
the questions for Sandeep, a DNS workaround and the alert call. A few of them are also scripts you can run.
Last updated: 2026-12-14.
## Modules
| Module | What it does | Used by |
|---|---|---|
| `human.py` | Human-speed pacing from `config/settings.json` `human_pace`: `pause(kind)` (between_jobs 60-150 s, between_pages 6-15 s, between_steps 3-7 s), `think()` (0.6-1.8 s), `type_text()` (60-140 ms per key). Site blocks: `check_block(text, site)` spots "too many attempts", 429, rate limit, "unusual traffic", records the site in `data/site_blocks.json` and raises `SiteBlocked`; the site is refused for 45 min. `pause_site(site, hours)` pauses a site by hand. `signin_allowed(site)`: at most 4 sign-in / code requests per site per hour (log in `data/signin_log.json`); `False` while the site is blocked. | every ATS script, JobPortals, EmailActions, ResponseHandler |
| `otp.py` | `find_code(since_ts, sender_regex, timeout, poll)`: newest 4-8 digit code from a Gmail mail (ADP, UKG ...); one Gmail login per wait, inbox re-checked every 20 s. `_creds()` and `_body()` give the Gmail login and mail text to other scripts. Login file: `ATS/email_config729.json`. The code is never printed. | ADP, BreezyHR, UKG, OracleRecruiting, SuccessFactors, Survey, EmailActions, ResponseHandler |
| `llm_answer.py` | DeepSeek answers for screening questions that have no rule: `ask_llm(question, kind, options, job)` (answer is one of the options for choice questions; `None` means "cannot answer from the real profile", so the job becomes `needs_review`). `llm_chat()`: DeepSeek first, NVIDIA only if DeepSeek fails; with `critical=False` NVIDIA first. Key lookup: env `DEEPSEEK_API_KEY`, `config/deepseek_key.json`, `shared/nvidia_keys/deepseek.json`, `shared/keysai/deepseek_key.json`. Cache `data/llm_answers.json`, review log `data/llm_qa_log.jsonl`. | guest_answers, EmailActions, ResponseHandler, eligibility, ask_user |
| `guest_answers.py` | Answer logic for guest-form ATS projects. Order for each question: 1. rule in `config/answers.json`; 2. DeepSeek (`llm_answer.py`); 3. fallback that keeps the application in consideration (user 2026-12-08): Yes for willingness, No for relatives / convictions / sponsorship, agree for acknowledgements, a neutral sentence for required text. Abroad answers: `set_job_location(location)` sets India or not; outside India the rule's `abroad` block overrides it (needs sponsorship, salary in USD). Also `title_ok()`, `captcha_present()`, `experience_summary()`. | ADP, Eightfold, Manatal, Phenom, SuccessFactors, Teamtailor, ZohoRecruit, JobPortals, `apply_guest_form.py` |
| `eligibility.py` | Is the job worth Sandeep's time? (2026-12-13) Reads the job page and gives `eligible` / `not_eligible` / `unclear` with reason. Hard stops by rule: citizenship, security clearance, no visa sponsorship, "must be authorised to work in <country>". Then DeepSeek for location (India, Gulf, remote open to India = fine), work mode and relevance. `find_job()` finds the job in our own `apply_results.jsonl` / `pulled_jobs.jsonl` (no network); `check_urls()` reads pages with Chrome, `http_text()` with plain HTTP, with a human pause before each page. Cache `data/eligibility.json`: one read per job, ever. | ResponseHandler, ADP follow-up |
| `ask_user.py` | Questions only Sandeep can answer (2026-12-12). `--scan-results`: `needs_review` applications of the last N hours in ADP, Phenom, Teamtailor, Manatal, ZohoRecruit, BreezyHR. `--scan-email`: mails that ask for a questionnaire, screening or assessment. One Telegram and one email per scan with a DeepSeek draft per question, marked FOR YOU (salary, notice, availability, references, motivation ...) or FOR SCRIPT (can be filled from the CV once approved). Each item is sent once (`data/ask_user_sent.json`). Corrected answers go into `config/answers.json`. | `Launchers/scheduled_email_actions.sh` |
| `dns_pin.py` | Chrome DNS workaround (2026-12-09): the home router sometimes fails to resolve ATS hosts. `chrome_dns_args(ADP_HOSTS / UKG_HOSTS)` looks each host up with `dig` through 1.1.1.1 / 8.8.8.8 and returns `--host-resolver-rules=...` for Chrome. | ADP, UKG (and referenced in EmailActions / JobPortals) |
| `common.py` | Workday project helpers (paths, `ats_workday.db`, password rules, `data/ats_credentials.json`, Workday URL parsing, stuck employers, Gmail link finder). Alerts: `notify(title, message, tags)` hands the message to `Claudes/shared/ntfy_gate.py`; it never raises. Since 2026-12-13 the gate sends to Telegram only; `email_self()` mails the Gmail account itself. | every ATS script, the `scheduled_*.sh` files |
| `apply_guest_form.py` | Applies to Greenhouse and Lever jobs through their public guest forms (no account). Dry run unless `--live`. Never solves a captcha, never ticks marketing boxes, never applies twice. Results in `ATS/Greenhouse/data` or `ATS/Lever/data`. | manual / link lists |
| `pull_guest_jobs.py` | Pulls open jobs for Teamtailor, Zoho and Manatal: company list from the Internet Archive index and earlier links, each company's job page (plain HTTP, 6-15 s apart), keeps titles that match `config/search_terms.json`; writes `<Project>/data/links_pulled.txt` and `pulled_jobs.jsonl`. HTTP 429 or a block page stops the run (45 min pause). | `scheduled_guest_ats.sh pull` (01:00) |
| `check_inbox.py` | Read-only Gmail search for "incomplete / complete your application / action required" mails, prints sender, date, subject and an excerpt. | by hand |
| `read_email.py` | Read-only: prints the text and links of the newest mail matching a Gmail search. | by hand |
| `make_cover_letter.py` | Builds `CV/Cover_Letter_Sandeep_Jain.pdf` from `config/cover_letter.md` (Playwright prints the PDF). | by hand, after editing the letter |
| `nvidia_llm.py` | Random NVIDIA NIM key loader and `nvidia_chat()`; the fallback when DeepSeek fails. Copy for ATS so it runs without `Claudes/`. | llm_answer |
| `nvidia_keys/`, `keysai/` | key files (`key1.json` ..., `deepseek.json`, `deepseek_key.json`); secrets, never copied into docs | llm_answer, nvidia_llm |
| `__init__.py` | empty; makes `shared` a package | - |
| `common.py.bak_*`, `guest_answers.py.bak_*`, `otp.py.bak_*` | backups before changes; not used | - |
## Usage
The modules are imported, not run. Scripts that can be run:
```
cd /Volumes/Seagate/Claudes/ATS
python3 shared/eligibility.py --url URL [--url URL ...] [--links-file F] [--title T --company C --location L] [--recheck]
python3 shared/ask_user.py --scan-results --scan-email --hours 24 --dry-run     # print only: nothing sent or recorded
python3 shared/apply_guest_form.py greenhouse|lever --job URL                    # dry run; --links-file F --max 10 --live to submit
python3 shared/pull_guest_jobs.py teamtailor|zoho|manatal --max-companies 150
python3 shared/check_inbox.py 10 "gmail search words"                            # days, then optional search
python3 shared/read_email.py "newer_than:2d from:example.com"
python3 shared/make_cover_letter.py
```
From Python: `from shared.human import pause, think, type_text, signin_allowed, check_block, SiteBlocked`;
`from shared.llm_answer import ask_llm, llm_chat`; `from shared import common as C; C.notify(title, message)`.
These commands open job pages, Gmail or an LLM: run them at human speed and rarely. Prefer `data/` and logs.
## Data and config it reads or writes
| Path | Used for |
|---|---|
| `ATS/config/settings.json` | `human_pace` values, notification settings |
| `ATS/config/applicant.json`, `answers.json`, `search_terms.json`, `cover_letter.md` | facts, answer rules, title keywords |
| `ATS/email_config729.json` | Gmail login (app password) for `otp.py` and `common.py`; never copy values anywhere |
| `ATS/data/site_blocks.json`, `signin_log.json` | blocks and sign-in counts (`human.py`) |
| `ATS/data/eligibility.json`, `ask_user_sent.json`, `llm_answers.json`, `llm_qa_log.jsonl` | caches and logs |
## History
- 2026-12-08: `guest_answers.py`: fallback that keeps applications in consideration (user decision).
- 2026-12-09: `human.py` (user rule: all network activity at human speed), `otp.py` with one Gmail login per wait, `dns_pin.py`, `check_inbox.py`, `read_email.py`.
- 2026-12-11: `common.notify` goes through the shared alert gate; `apply_guest_form.py` and `pull_guest_jobs.py` added.
- 2026-12-12: `ask_user.py` (questions for Sandeep); `guest_answers.py` abroad answers by job location.
- 2026-12-13: `eligibility.py` (job eligibility check before any "complete your application" work); alerts Telegram only.
## Open
- Docstrings in `llm_answer.py`, `make_cover_letter.py` and `common.py` still show Windows paths (`ATS\config`) and say "ntfy"; the code works on the Mac.
- `guest_answers.py` fallback answers "Yes" or a neutral sentence when no rule or AI answer exists; this was a user decision (2026-12-08) and is worth re-checking for abroad jobs.
- `eligibility.py` reads job pages by plain HTTP for the response handler; pages that need JavaScript return little text and give `unclear`.
- `nvidia_llm.py` needs the `openai` package; without it the NVIDIA fallback fails and only DeepSeek is left.
