# JobPortals: apply on job portals, and collect external links
Applies to jobs inside job portals the way the LinkedIn and Naukri scripts do (search, job page, Easy Apply, answer the
questions, submit): NaukriGulf, Hiredly and Bayt. It also reads Naukri jobs that apply on the company's own site, collects
Apply links from Europe boards, and hands every external link to the right ATS project (Workday, Breezy, ADP ...).
Volume is very low on purpose (user 2026-12-10: short runs first). Everything runs at human speed.
Last updated: 2026-12-14.
## What it does
| Part | Script | What it does | Applies? |
|---|---|---|---|
| Apply in the portal | `apply_portal.py <key>` | search with the keywords, open jobs whose title matches `ATS/config/search_terms.json`, Easy Apply, answer, submit | yes, with `--live` |
| Sign in once | `signin_portal.py <key>` | signs in with the saved Chrome profile of that portal; result in `data/signin_status.json` | no |
| Bayt profile | `bayt_profile.py`, `bayt_profile_steps.py` | fill the Bayt CV (Experience, Education, personal step) from `ATS/config/applicant.json` so Easy Apply stops asking | no |
| Naukri external links | `naukri_external_links.py` | opens Naukri jobs skipped as "Apply on company site", clicks the button, records the landing page and ATS (no sign-in) | no |
| Europe link collector | `collect_portal_links.py` | for boards with `"collect": true`: finds jobs, records the Apply target | no |
| Router | `route_external_links.py` | hands each external link to an ATS project (below). No network. | no |
| Probe | `probe_portals.py` | home page and one search page per portal, screenshots, one verdict line per portal | no |
| Shared code | `portal_common.py` | profile per portal, `Run` log, `goto`, block checks, sign-in helpers | - |
## Portals
| Portal | Key | State |
|---|---|---|
| NaukriGulf (Gulf) | `naukrigulf` | enabled, applies (9 min per day in the 12:30 run) |
| Hiredly (Malaysia) | `hiredly` | enabled, applies (6 min) |
| Bayt (Middle East) | `bayt` | enabled, applies (5 min) |
| karriere.at, willhaben (Austria), Jobindex (Denmark) | `karriere_at`, `willhaben_at`, `jobindex_dk` | `collect: true`: links only, nothing applied |
| FINN (Norway), The Hub, Jobat (Belgium), StepStone Belgium | `finn_no`, `thehub_nordic`, `jobat_be`, `stepstone_be` | excluded for good (`excluded: true`, `collect: false`): never attempted |
| Dice, JobStreet SG / MY, Reed, Totaljobs, CV-Library, StepStone, SEEK, Pracuj.pl | see `config/portals.json` | excluded for good: captcha, Cloudflare, 403, or an address the form does not accept (2026-12-10 / 11) |
| Just Join IT, No Fluff Jobs, NAV, Platsbanken, Duunitori, Oikotie | `justjoin_pl` ... | disabled; the 2026-12-10 probe could not read them (page layout unknown or DNS error) |
Eightfold and Avature are parked and handled elsewhere, not here. Portals that show a captcha, a bot check or a block page
are never solved or forced: a block pauses that portal for 45 minutes.
## Where external links go (`route_external_links.py`)
| Link type | Goes to |
|---|---|
| Workday | `ATS/data/ats_workday.db` (`workday_sites`, `workday_jobs`, status pending, source `naukri_ext`), so the 13:30 Workday run applies |
| Breezy, Teamtailor, Zoho, Manatal, ADP | `<Project>/data/links_pulled.txt`, read by that project's apply run |
| anything else (Lever, Greenhouse, others) | `data/external_unrouted.txt` (no apply script for it in this folder; Greenhouse / Lever have `ATS/shared/apply_guest_form.py`) |
Already routed links are remembered in `data/external_routed.json`.
## Files
| Path | What |
|---|---|
| `apply_portal.py`, `signin_portal.py`, `portal_common.py`, `probe_portals.py` | apply, sign in, shared code, probe |
| `bayt_profile.py`, `bayt_profile_steps.py` | Bayt profile (`bayt_profile.py.bak_20261213` = backup before 2026-12-13) |
| `naukri_external_links.py`, `collect_portal_links.py`, `route_external_links.py` | external-link chain |
| `config/portals.json` | portal list: key, name, URLs, `enabled`, `excluded`, `collect`, `parked`; `daily_minutes` (12), `keywords`, `title_exclude` |
| `data/apply_results.jsonl` | one line per job: portal, status (applied / failed / skipped / external / dry_run_ok / stopped) |
| `data/daily_usage.json` | minutes used per portal per day (limits the daily time) |
| `data/signin_status.json` | last sign-in result per portal |
| `data/probe_summary.json` | last probe verdict per portal |
| `data/naukri_external.jsonl`, `external_links.txt`, `external_routed.json`, `external_unrouted.txt`, `collected_seen.json` | external-link chain state |
| `profiles/<key>/` | one saved Chrome profile per portal (browser profiles: not listed or opened) |
| `logs/<key>/<time>/` | screenshots and logs per run and portal |
| `launchers/00_FIRST_TIME_LOGIN_Dice.command` | manual first sign-in for Dice (not used: Dice is excluded) |
| `/Volumes/Seagate/Launchers/scheduled_portals.sh` | 12:30 run; log `Launchers/logs/scheduled_portals.log` |
| `/Volumes/Seagate/Launchers/scheduled_naukri_external.sh` | 00:15 run; log `Launchers/logs/scheduled_naukri_external.log` |
Uses `ATS/shared/human.py` (pacing, blocks, sign-in limit), `ATS/shared/llm_answer.py` (DeepSeek),
`ATS/shared/guest_answers.py` and `ATS/config/answers.json` (answers, with the "abroad" answers: needs sponsorship, salary in USD),
`ATS/shared/otp.py` (Gmail codes), `ATS/shared/common.py` (`notify`).
## Usage
```
cd /Volumes/Seagate/Claudes/ATS/JobPortals
python3 apply_portal.py bayt                       # dry run: fills every step, stops before the final Submit
python3 apply_portal.py naukrigulf --live --minutes 9 --max 50   # submits; --minutes = budget for this run
python3 signin_portal.py bayt                      # one sign-in attempt (max 4 per portal per hour)
python3 bayt_profile.py                            # look only: list the wizard fields
python3 bayt_profile.py --save                     # fill the Experience step and save
python3 bayt_profile.py --cv-education             # add Education on the CV page (mycvs), then verify
python3 bayt_profile_steps.py --save               # Education and personal step of the wizard
python3 naukri_external_links.py --max 40 --days 30
python3 collect_portal_links.py [key ...] --per-board 12
python3 route_external_links.py
python3 probe_portals.py [key ...]                 # read-only probe, default: every enabled portal
```
Every command that opens a site runs at human speed: 60-150 s between applications, 6-15 s between pages, 3-7 s per form step.
Do not repeat probes or sign-ins against a site; read `logs/` first.
## Schedule
- 12:30 daily: `scheduled_portals.sh 20` (NaukriGulf 9 min, Hiredly 6, Bayt 5; 20 min hard stop; waits up to 60 min for other jobs).
- 00:15 daily: `scheduled_naukri_external.sh 40`: `naukri_external_links.py --max 40 --days 30`, then `collect_portal_links.py --per-board 12`, then `route_external_links.py`, then one alert.
- Helpers: `jobportals_scheduled_daily1230.command`, `naukri_external_scheduled_daily0015.command` (each closes its own Terminal window).
## History
- 2026-12-10: built. Probe of 25 portals; Dice, JobStreet, Totaljobs, CV-Library, StepStone, SEEK, Pracuj showed a captcha or block and were parked; 12 minutes a day in total.
- 2026-12-11: only portals that passed their tests run (NaukriGulf, Hiredly, Bayt). Bayt profile completed (Experience), screened-out jobs skipped.
  Added `naukri_external_links.py`, `collect_portal_links.py`, `route_external_links.py`. Parked portals made permanent exclusions. 00:15 external-links run scheduled.
- 2026-12-12: Europe boards FINN, The Hub, Jobat and StepStone BE excluded (`config/portals.json`, last edited 2026-12-12).
- 2026-12-13: Bayt mailed "Employers want to see your education". `bayt_profile.py --cv-education` added: Education is now saved on the CV page itself (CV 48% complete, was 37%).
## Open
- `data/apply_results.jsonl` (93 lines): NaukriGulf 12 applied, 7 external; Hiredly 30 skipped, 6 failed, none applied; Bayt 14 failed, none applied.
  Hiredly and Bayt need a look at why jobs fail.
- Bayt CV is 48% complete; the rest of the profile is not filled yet.
- 2026-12-13 00:15: the Naukri external checker hit "geckodriver unexpectedly exited" (status -9) and found nothing that night; the boards and the router still ran.
- External links for Lever, Greenhouse and other ATS stay in `data/external_unrouted.txt` (46 lines); the router does not hand them to `apply_guest_form.py` yet.
- `signin_status.json` still shows `wrong_password` for NaukriGulf and Reed from 2026-12-10 (NaukriGulf applies since, so this entry is old).

- 2026-12-14: Bayt mobile number verified (one-time, `bayt_verify_mobile.py`). Bayt 'you do not meet one or more
  requirements' box -> 'I understand and want to apply anyway' is clicked (user); 'For <country> residents only' ->
  skipped. Hiredly name / phone country / Nationality fixed. Run 30 min: NaukriGulf 10, Bayt 8, Hiredly 8.
