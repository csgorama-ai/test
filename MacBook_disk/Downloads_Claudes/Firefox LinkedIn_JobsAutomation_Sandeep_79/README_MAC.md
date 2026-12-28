# Mac transfer notes — Firefox LinkedIn Easy Apply (Sandeep / 79)

This project was built on Windows. Shared pieces that used to live **outside** this folder were copied into `shared/` so you can zip **only this project** and move it to a MacBook.

Goal on Mac: short runs (~20 minutes), several times a day — not one long continuous session.

## What to bring over

Zip the whole project folder. Make sure these are included (some are gitignored but present on disk):

| Path | Why |
|------|-----|
| `shared/` | Vendored modules, keyword JSONs, DBs, CV, exclusions |
| `shared/keysai/` | DeepSeek / API key JSON |
| `shared/nvidia_keys/` | NVIDIA NIM key JSONs |
| `firefox_user_data/` | Existing LinkedIn login/session (optional; otherwise sign in once on Mac) |
| `config/`, `src/`, `batch/` | This project’s Firefox runner |

You do **not** need sibling folders like `E:\Claudes\LinkedIn_JobsAutomation` or `E:\Claudes\CRM` on the Mac — their needed content is under `shared/`.

## What was copied into `shared/`

```
shared/
  LinkedIn_JobsAutomation/
    config/          common_keywords.json, exclusion_keywords.json,
                     category_limits.json, linkedin_limits.json, …
    data/            linkedin_jobs.db, job_faq.db
    src/             Zlinkedin_jobs_apply.py (+ CV under src/CV/)
    suite_scripts/src/   Zlinkedin_*.py, nvidia_llm.py
    CV/              Profile SandeepJain.pdf, Profile_Sandeep_Sep26.txt
  CRM/Configs/       common_exclusions.db
  Job_Application_FAQs/   Profile Sandeep Sep26.docx
  ntfy_notifier.py
  keysai/            deepseek_key.json (and related)
  nvidia_keys/       key-01.json … key-32.json
```

Inventory detail: `shared/README_FOR_MAC.md`.

## Still Windows paths (rewrite on Mac)

Scripts and config still point at `E:\Claudes\...`. Retarget them to the local `shared/` tree (and Mac Firefox paths). Important ones:

| Current Windows path | Use instead (inside this project) |
|----------------------|-----------------------------------|
| `E:\Claudes\LinkedIn_JobsAutomation` | `shared/LinkedIn_JobsAutomation` |
| `...\LinkedIn_JobsAutomation\data\linkedin_jobs.db` | `shared/LinkedIn_JobsAutomation/data/linkedin_jobs.db` |
| `...\config\common_keywords.json` (and exclusion / category JSONs) | `shared/LinkedIn_JobsAutomation/config/...` |
| `E:\Claudes\CRM\Configs\common_exclusions.db` | `shared/CRM/Configs/common_exclusions.db` |
| `E:\Claudes\Job_Application_FAQs\Profile Sandeep Sep26.docx` | `shared/Job_Application_FAQs/...` |
| `E:\Claudes\keysai\deepseek_key.json` | `shared/keysai/deepseek_key.json` |
| `E:\Claudes\nvidia keys2\` | `shared/nvidia_keys/` |
| `E:\Claudes\ntfy_notifier.py` | `shared/ntfy_notifier.py` |
| `C:\Program Files\Mozilla Firefox\firefox.exe` | Mac Firefox app path |
| `...\firefox_user_data` | This project’s `firefox_user_data/` on Mac |

Also rewrite the `.bat` launcher (PowerShell / `taskkill`) into a Mac shell script. The runner already aims for a **20-minute hard stop**.

## Project pieces that stay as-is

- `src/run_easy_apply_firefox.py` — main Easy Apply entry
- `src/firefox_session.py` — Firefox + Marionette (port **2828**)
- `config/account_firefox.json` — account / URLs / profile paths
- Application email: `jainsandeep729@gmail.com` (no LinkedIn password in files; session is cookies in `firefox_user_data/`)

## Suggested Mac rewrite order

1. Point `original_project` / `shared_jobs_db` / keyword JSON / exclusions / keys at `shared/...`.
2. Fix Firefox binary + profile path for macOS.
3. Replace `batch\*.bat` with a short shell launcher + 20-minute kill.
4. First run: open the dedicated profile, sign in to LinkedIn once if `firefox_user_data` was not transferred.
5. Smoke-test one short cycle before scheduling multiple daily spells.

## Daily Easy Apply schedule (launchd, 07:00 IST)

Durable system schedule — no Cursor/AI chat required. Keep the Mac awake yourself (`./keep_awake.sh` + AC power).

| Item | Value |
|------|--------|
| Label | `com.sandeep.linkedin.easyapply.daily0700` |
| Plist (installed) | `~/Library/LaunchAgents/com.sandeep.linkedin.easyapply.daily0700.plist` |
| Plist (in repo) | `launchd/com.sandeep.linkedin.easyapply.daily0700.plist` |
| StartCalendarInterval | Hour=`7`, Minute=`0` (local time; Mac TZ = Asia/Kolkata) |
| Command | `/bin/zsh …/src/run_double_prove_cycles.sh` |
| Behavior | Cycle 1 → 15 min buffer → Cycle 2 if clean; Wave 1 force-apply=1 |

**Install / reload** (does not start Easy Apply immediately):

```bash
cd ~/Downloads/Claudes/Firefox\ LinkedIn_JobsAutomation_Sandeep_79
zsh src/install_daily_0700_launchagent.sh
```

**Disable / unload:**

```bash
launchctl bootout gui/$(id -u)/com.sandeep.linkedin.easyapply.daily0700
rm -f ~/Library/LaunchAgents/com.sandeep.linkedin.easyapply.daily0700.plist
```

**Status:**

```bash
launchctl print gui/$(id -u)/com.sandeep.linkedin.easyapply.daily0700 | head -40
```

One-shot overnight wait (optional; LaunchAgent is the durable path): `src/arm_double_prove_overnight.sh` waits until 07:00 IST then runs the same double-prove script.

## 2026-12-27 (user): 3 waves a day
Easy Apply now runs **3 waves**: **03:10**, **10:45**, **18:30**. The 23:50 wave 4 (`com.sandeep.linkedin.easyapply.wave4`)
is stopped (plist in `~/Library/LaunchAgents/_disabled/`). Likes moved to **03:42** (after wave 1).

## 2026-12-26 (user): waves spread over the day, plus a 2-like job
- The 4 Easy Apply waves are now **4 separate scheduled runs**, each ONE wave (~18-22 min, own hard stop), hours apart:
  **08:10** (wave 1, force-apply, waits for the morning Instagram run), **10:45**, **18:30**, **23:50**
  (`src/run_single_wave.sh <n>` -> `LINKEDIN_SINGLE_WAVE=<n> python3 src/run_easy_apply_firefox.py`;
  launchd `com.sandeep.linkedin.easyapply.daily0700` / `.wave2` / `.wave3` / `.wave4`). Before: one 2-hour run,
  4 waves with 15-minute gaps. `run_double_prove_cycles.sh` (the old one-run schedule) is unchanged and still works by hand.
- **Likes** (`src/like_founder_posts.py`, daily **03:15**, `Launchers/scheduled_linkedin_likes.sh`): at most **2** likes
  on posts about investment / founders / builders / grants / startups / incubation / accelerators; 1-2 random search
  words per day; **hard stop 5 min**; never the same post twice (`data/linkedin_likes.db`); Telegram one status line,
  FAILED / NOT run / STOPPED on problems. At least 1 h from every wave.
- Note: the X campaign Firefox (@bangles65) uses the same automation port 2830 - the X jobs (06:00 / 13:50 MP replies,
  Mon 12:16 tweets, 23:10 likes) are scheduled away from the LinkedIn runs, and the like wrapper waits for them.
