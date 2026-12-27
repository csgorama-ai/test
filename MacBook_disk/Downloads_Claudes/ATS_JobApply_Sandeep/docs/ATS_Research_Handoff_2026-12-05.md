# ATS Research Handoff — 2026-12-05

Practical handoff for continuing **non-LinkedIn** ATS apply work on another PC.  
Compiled from existing trials only — **no new applies** were run for this document.

---

## 1. Purpose / scope

| Item | Detail |
|------|--------|
| Goal | Feasibility of automated **register (if needed) + apply** on external ATS / company career sites |
| Out of scope | LinkedIn Easy Apply; wiring into the Firefox LinkedIn runner |
| Verdict so far | **No clean no-captcha successful apply** across Greenhouse → Lever → Ashby → Workday → SmartRecruiters → BambooHR → Jobvite |
| LinkedIn project | `/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79` — **Easy Apply only**; external cards are skipped (`skipped-external`). Do not modify or wire ATS into it. |

Capability note (store): LinkedIn project has **no** Greenhouse/Lever/Workday/Ashby handlers.

---

## 2. Project paths

| Role | Path |
|------|------|
| **ATS project (standalone)** | `/Users/sandeepjain/Downloads/Claudes/ATS_JobApply_Sandeep` |
| LinkedIn Firefox (untouched) | `.../Firefox LinkedIn_JobsAutomation_Sandeep_79` |
| Gmail App Password JSON (IMAP) | `/Users/sandeepjain/Downloads/Claudes/gmail_jainsandeep729/email_config729.json` |
| Shared venv used in trials | `/Users/sandeepjain/Downloads/Claudes/.venv` |
| This handoff (Downloads) | `/Users/sandeepjain/Downloads/ATS_Research_Handoff_2026-12-05.md` |
| Optional project copy | `ATS_JobApply_Sandeep/docs/ATS_Research_Handoff_2026-12-05.md` |

### Scaffolded layout

```
ATS_JobApply_Sandeep/
  README.md
  .gitignore                    # secrets, .env, CV/, logs/, data/, *.local.json, browser profiles
  config/
    settings.example.json       # live_apply: false by default
    applicant.example.json
    settings.local.json         # gitignored
    applicant.local.json        # gitignored
  src/
    main.py                     # --ats <vendor> [--live|--dry-run]
    run_until_success.py        # workday→smartrecruiters→bamboohr→jobvite loop
    discover.py                 # public board/API discovery (no LinkedIn scrape)
    form_fill.py                # identity-safe fill (never dummy email/phone/name)
    browser_utils.py
    email_inbox.py              # Gmail IMAP verification codes
    ats/{greenhouse,lever,ashby,workday,smartrecruiters,bamboohr,jobvite}.py
  CV/                           # gitignored resumes
  data/                         # gitignored result JSON
  logs/                         # gitignored screenshots
```

### Git (project)

- Branch at trial time: under Claudes ATS repo (`main` commits observed).
- Commits seen: `7524fc5` initial scaffold; `9549282` Lever path + Greenhouse fixes / stop on Lever hCaptcha.
- Later vendor modules and one-shot scripts were exercised live; many result artifacts are under `data/` + `logs/` (gitignored).

**Must stay separate from LinkedIn runner** — no imports, no shared overnight flags, no writing into LinkedIn DB.

---

## 3. Applicant / run conventions

| Convention | Value / rule |
|------------|----------------|
| Apply email | **`jainsandeep729@gmail.com` only** — never placeholders like `44444` |
| Dummy answers | OK for non-identity questions |
| Identity fields | Always from `applicant.local.json` via `form_fill.fill_identity` / `apply_email` |
| Browser | Playwright **headed** Chrome (`browser_channel: chrome`) |
| Live submit gate | `settings.local.json` → `live_apply: true` **or** CLI `--live` |
| Dry fill | `--dry-run` / `live_apply: false` |
| Email verification | IMAP via `email_config_path` → `gmail_jainsandeep729` project |
| One vendor at a time | User preference during research |
| Captcha policy | Skip / stop when **visible** captcha wall; do not solve captchas |

### Example applicant shape (`config/applicant.example.json`)

- `first_name` / `last_name` / `full_name`: Sandeep Jain  
- `email`: `jainsandeep729@gmail.com`  
- `phone`: `+919860090620`  
- `location`: India  
- `work_authorized` / `needs_sponsorship` as configured locally  

Do **not** commit `*.local.json`, App Passwords, CVs, or browser profiles.

---

## 4. Discovery approach

Prefer **public board APIs / known career URLs** — not LinkedIn scrape.

| ATS | Discovery pattern | Module |
|-----|-------------------|--------|
| Greenhouse | `https://boards-api.greenhouse.io/v1/boards/{board}/jobs` → apply `https://boards.greenhouse.io/{board}/jobs/{id}` | `discover_greenhouse` |
| Lever | `https://api.lever.co/v0/postings/{board}?mode=json` → `{hostedUrl}/apply` | `discover_lever` |
| Ashby | `https://api.ashbyhq.com/posting-api/job-board/{board}` | `discover_ashby` |
| Workday | Seeded public CDN URLs (`*.myworkdayjobs.com/...`) | `discover_workday` |
| SmartRecruiters | Seeded job URL (`jobs.smartrecruiters.com/{company}/...`) | `DEFAULT_URL` in module |
| BambooHR | Seeded `{tenant}.bamboohr.com/careers/{id}` | `DEFAULT_URL` |
| Jobvite | Seeded `jobs.jobvite.com/{company}/job/{id}/apply` (many boards 404 → support) | `DEFAULT_URL` (stale Point of Rental URL) |

Greenhouse tip from code: prefer **boards.greenhouse.io** hosted URL; company career wrappers (e.g. Asana `#grnhse_app`) often break submit.

---

## 5. Vendor-by-vendor findings

Overall: **applied = false** for a trustworthy no-captcha success. Ashby once reported `applied=true` with `recaptcha` still present — treat as **false positive** (see §6).

### Summary table

| Vendor | URL(s) tried | Guest vs account | Registered? | Applied? | Captcha | Concrete blockers | Result JSON | Screenshots |
|--------|--------------|------------------|-------------|----------|---------|-------------------|-------------|-------------|
| **Greenhouse** | GitLab `boards.greenhouse.io/gitlab/jobs/8771512002`; Asana `boards.greenhouse.io/asana/jobs/8305286` (+ company apply wrapper) | Guest | Yes (guest identity) | No | Script tags present; not treated as hard wall after user stop | Resume still required / custom dropdowns empty (GitLab); Asana embed → `submit_clicked=False` | `data/apply_results_history.json` entries 0–2 | `logs/greenhouse_8771512002.png`, `logs/greenhouse_8305286.png` |
| **Lever** | `https://jobs.lever.co/slate/152d7b37-f4d8-473e-9cb0-ee2f11f6dc4a/apply` | Guest | Yes | No | **hCaptcha** (`captcha_walled=true`) | Board scan: sampled public boards all had captcha markers | history entry 3; store note `ats-lever-captcha-wall.md` | `logs/lever_152d7b37-f4d8-473e-9cb0-ee2f11f6dc4a.png` |
| **Ashby** | Fieldguide `.../fieldguide/3b0220e9-.../application`; Meow `.../meow/0921a96a-.../application` | Guest | Yes | **False / unreliable** | **reCAPTCHA** (Meow hard wall; Fieldguide had DOM recaptcha + false success) | Meow: captcha before real success; Fieldguide: redirect / incomplete; retry: submit not visible, landed on marketing site | `data/ashby_meow_result.json`, `data/ashby_retry_result.json`, history entry 4 | `logs/ashby_*.png` |
| **Workday** | HPE `hpe.wd5.myworkdayjobs.com/.../Software-Engineer_1215279`; also `web.wd1.../R15216` | **Account create** | Yes (HPE account with real email after overlay fix) | No | None observed | `click_filter` overlay blocked Create Account until fixed; then stuck on My Information / required Workday widgets; early `TypeError` in `_fill_workday_form` arg count | `data/workday_*.json`, history 5–6 | `logs/workday_*.png` |
| **SmartRecruiters** | M3USA `jobs.smartrecruiters.com/M3USA/744000158548119-software-engineer-remote-` → oneclick-ui | Guest Easy Apply (no “Continue with Google” on this board — only **Apply With Indeed**) | Guest identity filled once | No | None visible | **City** autocomplete required (`#spl-form-element_10`); open experience edit rows missing Titles; Google OAuth path **not offered** on this posting | `data/smartrecruiters_full_e2e.json`, `data/smartrecruiters_google_e2e.json` | `logs/smartrecruiters_full_e2e.png`, `logs/sr_google_*.png` |
| **BambooHR** | `https://aacb.bamboohr.com/careers/63` (Customs Trade Compliance Specialist) | Guest form | Yes (oneshot filled email) | No | **Visible reCAPTCHA** before submit | Form fillable (18 fields); stop on captcha — **done / do not retest unless asked** | `data/bamboohr_e2e.json`, `data/bamboohr_oneshot.json` | `logs/bamboohr_e2e.png`, `logs/bamboohr_oneshot*.png` |
| **Jobvite** | Dead: `jobs.jobvite.com/pointofrental/job/oPHjyfw7/apply` → support `?invalid=1`; Live attempt: Nutanix `jobs.jobvite.com/nutanix/job/oY76Afwv/apply` | Consent gate then apply | Consent only / incomplete | No | None on consent page | Many tenant boards redirect to Job Seeker Support; Nutanix stuck on **Data Consent** (location select + Submit) — **stopped by user before form fill finished** | `data/jobvite_e2e.json`, `data/jobvite_oneshot.json`, `data/jobvite_live.json` | `logs/jobvite_*.png` |

### Trial order (as run)

1. Greenhouse (multiple boards) → stopped  
2. Lever → captcha wall → stopped  
3. Ashby → captcha / false success  
4. Workday → account created, form stuck  
5. SmartRecruiters → fuller retest + Google attempt (Google CTA absent)  
6. BambooHR → captcha wall (done)  
7. Jobvite → incomplete → **user stop: end all ATS attempts**

---

## 6. Known false positives / detection caveats

| Issue | Detail |
|-------|--------|
| Ashby “applied=true” | History entry for Fieldguide marked applied while captcha markers / incomplete UX remained; Meow run correctly set `captcha_walled` with `still_has_submit=true` |
| Thank-you / success selectors | Easy to match marketing “Thank” copy or leftover Apply buttons — prefer success **and** absence of apply form fields |
| Captcha DOM vs visible | Script tags / hidden iframes ≠ wall; BambooHR oneshot correctly required **visible** recaptcha before submit |
| Workday email = `44444` | Blind OTP/dummy fill into `type=text` email — fixed by identity-safe `form_fill.py` (never dummy identity) |
| Jobvite “registered=true” | Oneshot marked `guest_form_attempted` with **no email field** (only consent dropdown) — treat as incomplete |
| SmartRecruiters Apply spam | Clicking green **Next**/Apply without City autocomplete → repeated validation errors, not success |

---

## 7. Code inventory (`src/`)

| Module | Role |
|--------|------|
| `main.py` | CLI: `--ats {greenhouse,lever,ashby,workday,smartrecruiters,bamboohr,jobvite}` + `--live` / `--dry-run` |
| `run_until_success.py` | Sequential try Workday → SmartRecruiters → BambooHR → Jobvite; stop on first no-captcha apply |
| `discover.py` | Public API / seeded URL discovery per ATS |
| `form_fill.py` | `apply_email`, `fill_identity`, `fill_dummy_non_identity`, OTP-only helpers — **protects email/phone/name** |
| `browser_utils.py` | Launch Chrome, captcha/human-gate heuristics, fill/click/upload helpers, screenshots |
| `email_inbox.py` | IMAP poll for verification codes / links |
| `config_loader.py` | Load settings/applicant + email credentials paths |
| `ats/greenhouse.py` | Guest Greenhouse apply (iframe-aware) |
| `ats/lever.py` | Lever guest apply; stop if captcha |
| `ats/ashby.py` | Ashby guest apply |
| `ats/workday.py` | Account create + My Information fill; IMAP verify |
| `ats/smartrecruiters.py` | One-shot Easy Apply path (guest) |
| `ats/bamboohr.py` | BambooHR careers form |
| `ats/jobvite.py` | Jobvite apply (**DEFAULT_URL still Point of Rental — invalid**; use Nutanix-style live URL if ever resumed) |

---

## 8. What NOT to redo

Unless explicitly asked for a **retest**:

- **Lever** public boards already scanned → hCaptcha-walled  
- **Ashby Meow / Fieldguide** samples → reCAPTCHA / unreliable success  
- **BambooHR AACB #63** → visible reCAPTCHA after full fill (**marked done**)  
- **Greenhouse** rabbit-hole on resume/dropdown/Asana embed (user already stopped GH)  
- **SmartRecruiters M3USA** was already retested more fully once (guest + attempted Google; Google CTA not present)  
- Do **not** reopen LinkedIn Firefox project for ATS  

---

## 9. Open / unfinished

| Item | Status |
|------|--------|
| Clean no-captcha apply | **Not achieved** |
| Jobvite Nutanix | Consent page reached; location select + Submit not completed through to identity form before stop |
| Workday HPE | Account exists for `jainsandeep729@gmail.com`; My Information / required widgets unfinished |
| SmartRecruiters City widget | Autocomplete place-of-residence still unsolved in automation |
| `jobvite.py` DEFAULT_URL | Still dead Point of Rental URL |
| Captcha-solving | Intentionally out of scope |

---

## 10. Suggested next steps (other PC)

1. Copy/clone `ATS_JobApply_Sandeep`; create `settings.local.json` + `applicant.local.json` from examples.  
2. Point `email_config_path` at a local Gmail App Password JSON (**never commit**).  
3. Place PDF under `CV/`.  
4. Use shared/project venv with Playwright + Chrome.  
5. Prefer **new boards/vendors** not already captcha-walled; keep **one ATS at a time**.  
6. Keep `live_apply` false until ready; reuse `form_fill` / `browser_utils`.  
7. If resuming Jobvite: start from a **live** `jobs.jobvite.com/{tenant}/job/.../apply`, complete **Data Consent** (select location → Submit), then fill identity with `jainsandeep729@gmail.com`.  
8. If resuming Workday: reuse existing account; focus on Workday SPA widgets / required fields — not registration.  
9. Treat success only when thank-you is clear **and** form/captcha gone.  
10. Do not solve captchas; skip and log `captcha_walled`.

### Quick run commands

```bash
cd /path/to/ATS_JobApply_Sandeep
PY=/path/to/.venv/bin/python

$PY -u src/main.py --ats workday --dry-run
$PY -u src/main.py --ats workday --live
# or sequential (skips GH/Lever):
$PY -u src/run_until_success.py
```

---

## 11. Artifact index (this machine)

### `data/*.json` (results)

- `apply_results.json` — last write (Jobvite oneshot snapshot)  
- `apply_results_history.json` — 14 chronological attempts  
- `ashby_meow_result.json`, `ashby_retry_result.json`  
- `bamboohr_e2e.json`, `bamboohr_oneshot.json`  
- `jobvite_e2e.json`, `jobvite_oneshot.json`, `jobvite_live.json`, `jobvite_discover.json`  
- `smartrecruiters_full_e2e.json`, `smartrecruiters_google_e2e.json`  
- `workday_probe.json`, `workday_inspect.json`, `workday_click_filter_fix.json`  

### `logs/*.png` (cite only; binaries not embedded)

Greenhouse, Lever, Ashby, Workday, SmartRecruiters (`smartrecruiters_*`, `sr_google_*`), BambooHR, Jobvite (`jobvite_*`).

### Store notes (Project Context)

- `internal/ats-apply-capability.md` — LinkedIn project cannot ATS-apply  
- `internal/ats-jobapply-scaffold.md` — new project creation  
- `internal/ats-lever-captcha-wall.md` — Lever hCaptcha stop  
- `internal/ats-research-handoff-brief.md` — this document’s brief  

---

## 12. Bottom line

Standalone ATS project exists and was exercised end-to-end across seven vendors with real email **`jainsandeep729@gmail.com`**.  
**No verified captcha-free application succeeded.** Highest-friction patterns: Lever/Ashby/BambooHR captchas; Workday SPA account UX; SmartRecruiters autocomplete/required sections; Jobvite dead boards + consent gate.  
Resume on another PC from this file + `ATS_JobApply_Sandeep` code/results — **without** touching the LinkedIn Easy Apply runner.
