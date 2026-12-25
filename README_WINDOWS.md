# ATS on Windows 10: setup guide

This guide is for Sandeep and for the AI agent on the Windows 10 laptop that does the migration.
The project comes from a Mac (macOS, zsh, launchd). The Python code is portable. The scheduling wrappers are zsh scripts, and the agent has to rewrite them in PowerShell and set them up in Task Scheduler.

Built on 22 Dec 2026 from `/Volumes/Seagate/Claudes/ATS` on the Mac.

---

## 1. What is in the zip

| Path | What it is |
|---|---|
| `ATS/` | The whole ATS project: Workday, ADP, BreezyHR, JobPortals, guest-form ATSs (Teamtailor, Manatal, Zoho, Phenom ...), `shared/`, `config/`, `data/` (all databases, links and results) |
| `ATS/shared_from_outside/Claudes_shared/` | `ntfy_gate.py` (the notification gate that `shared/common.py` imports) and its README. On the Mac it lives in `/Volumes/Seagate/Claudes/shared` |
| `ATS/shared_from_outside/Launchers/` | The zsh wrappers the Mac schedules call, plus `preflight.sh` (internet and browser-in-use check), `hard_stop.sh` (time limit watchdog) and `job_counts.py` (submitted/failed counts for the status message). On the Mac they live in `/Volumes/Seagate/Launchers` |
| `ATS/shared_from_outside/launchd_schedules/` | The 10 Mac schedule files (`.plist`). Read them for the times; they do not run on Windows |
| `ATS/README_WINDOWS.md` | This file |

**Not included, on purpose:**
- Logs, screenshots, backups (`*.bak*`), `__pycache__`, and the browser profiles. Mac browser profiles cannot be decrypted on Windows, so every portal needs a fresh login once (section 6).
- The Mac's Telegram bot token and chat id. The laptop gets its own bot (section 4).

**Included, with Sandeep's OK:** `email_config729.json` (the Gmail app password, the same one the Mac uses; section 5), the AI keys in `shared/nvidia_keys`, `shared/keysai`, and `config/deepseek_key.json` if present, and the site logins in `data/ats_credentials.json`. Do not commit these files to any public repo (the project's `.gitignore` already lists `email_config729.json`), and do not paste them into chat or logs. Delete the zip from Google Drive after the laptop has unpacked it.

---

## 2. Install (one time)

1. **Python 3.12 or 3.13** from https://www.python.org/downloads/windows/. Tick **"Add python.exe to PATH"** in the installer. Avoid the Microsoft Store version.
2. **Google Chrome** (most apply scripts use Playwright with `channel="chrome"`).
3. **Firefox**: the Naukri external-links job (`JobPortals/naukri_external_links.py`) and parts of Workday use Firefox.
4. **Brave**: only if the Workday search generator (`Workday/01_Generate_Workday_Searches/run_searches_in_brave.py`) is going to be used.
5. Unzip to **`C:\Claudes`** (the zip holds the `ATS` folder, so you get `C:\Claudes\ATS`). Keep the path short: Windows 10 Explorer fails on paths over 260 characters. If Explorer still says the zip is damaged, check the download first in PowerShell: `Get-FileHash .\ATS_Win10_2026-12-25.zip` must match the SHA-256 Sandeep sends, and the size must be 11,085,425 bytes or close to it (a smaller file means Google Drive did not finish). Alternative: `tar -xf ATS_Win10_2026-12-25.zip -C C:\Claudes`.
6. In PowerShell:
   ```powershell
   cd C:\Claudes\ATS
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   pip install playwright selenium requests openai
   python -m playwright install chromium firefox
   ```
7. Quick check: `python -c "import sys; sys.path.insert(0,'.'); from shared import common"` should print nothing.

---

## 3. Mac-only code to fix

| File | Mac code | Windows change |
|---|---|---|
| `shared/common.py` line ~334 | adds `/Volumes/Seagate/Claudes/shared` to `sys.path` for `ntfy_gate` | point at `C:\Claudes\ATS\shared_from_outside\Claudes_shared` (build it from the project folder, no hard-coded drive) |
| `shared/ask_user.py` line 32 | same path | same fix |
| `ADP/03_Followup_Incomplete/followup_incomplete.py` line 145 | same path | same fix. This job stays on the Mac anyway |
| `shared_from_outside/Claudes_shared/ntfy_gate.py` | `import fcntl` (lock file); `EMAIL_CONFIG` under `/Volumes/Seagate/...`; Telegram token under `~/Downloads/Claudes`; `config/settings.json` under `/Volumes/Seagate/...` | use `msvcrt.locking` or a simple lock file instead of `fcntl`; resolve paths relative to the project; read the **new** bot token and chat id from files outside the project (section 4); when there is no email config, skip the hourly email digest without failing |
| `JobPortals/naukri_external_links.py` line 64 | `/Applications/Firefox.app/Contents/MacOS/firefox` | `C:\Program Files\Mozilla Firefox\firefox.exe` |
| `Workday/01_Generate_Workday_Searches/generate_workday_searches.py` line 37 | checks `/Applications/<app>.app` | check `Program Files` instead |
| `Workday/01_Generate_Workday_Searches/run_searches_in_brave.py` line 31, `Survey/brave_collect.py` line 32 | Brave under `/Applications` | `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe` |
| `shared/nvidia_llm.py` | already checks `E:\Claudes\nvidia keys2` or `CLAUDES_ROOT/nvidia_keys` | set `CLAUDES_ROOT=C:\Claudes\ATS\shared` or leave it; `shared/nvidia_keys` is used as the fallback |

Also check for:
- `caffeinate`: on Windows, use the power settings in section 8 instead.
- `pgrep`/`pkill`: use `Get-CimInstance Win32_Process | Where-Object CommandLine -match '...'`.
- Browser profile folders: let them be created fresh under `C:\Claudes\ATS\...`.

Search for any remaining Mac paths with:
`Select-String -Path C:\Claudes\ATS\* -Pattern '/Volumes/','/Applications/','Downloads/Claudes' -Include *.py,*.sh -Recurse`

---

## 4. Notifications (Telegram)

- Create a **new Telegram bot** for the laptop with @BotFather. Do not reuse the Mac bot.
- Save the token and chat id in two text files **outside** the project folder, for example `C:\Users\<you>\Claudes_secrets\telegram_token.txt` and `telegram_chat_id.txt`. Never put them inside a script.
- Telegram carries only status lines and ACTION lines, as on the Mac. Every message starts with "Laptop" so Sandeep can tell the two machines apart.

---

## 5. Gmail (included, same app password as the Mac)

Some apply jobs read Gmail over IMAP for account verification links and one-time codes:
- **Workday apply**: `Workday/03_Apply_Workday_Jobs/apply_workday_jobs.py` uses `find_verification_link` in `shared/common.py`.
- **ADP apply**, **OracleRecruiting**, **SuccessFactors**: `shared/otp.py`, which reads `email_config729.json`.

Sandeep decided (25 Dec 2026) to use the **same Gmail app password** as the Mac. It is in the zip as `ATS/email_config729.json`, so it lands at `C:\Claudes\ATS\email_config729.json`. Some scripts still look for it at `/Volumes/Seagate/Claudes/ATS/email_config729.json` (for example `ntfy_gate.py`). Change those to a path relative to the project. So Workday apply and ADP apply can move to the laptop.

Both machines now read the same inbox. A verification code or link can be picked up by the wrong run if the Mac and the laptop sign up or log in at the same time. Keep IMAP-using jobs on one machine at a time, and keep the Gmail IMAP checks at human speed (one check every 10-15 s while waiting for a code, not faster).

The following stay on the Mac, because they read or act on the mailbox in bulk: ADP follow-up (`followup_incomplete.py`), Breezy verify (`verify_breezy_applications.py`), `ResponseHandler/`, `EmailActions/`.

---

## 6. Which jobs move

Times are the Mac schedule (India time). On the laptop they can be shifted, for example into a 19:00-07:00 night run, but **only one job at a time**.

| Mac time | Job | Wrapper (in `shared_from_outside/Launchers`) | Python command(s) | Avg run | Gmail? | Moves? |
|---|---|---|---|---|---|---|
| 00:15 | Naukri external links | `scheduled_naukri_external.sh` | `JobPortals/naukri_external_links.py --max N --days 30`, `collect_portal_links.py --per-board 12`, `route_external_links.py` | - | no | yes (needs a Naukri login in the Firefox profile) |
| 01:00 | Guest ATS pull | `scheduled_guest_ats.sh pull` | `shared/pull_guest_jobs.py <ats> --max-companies 150` per ATS, `Phenom/01_Pull_Jobs/pull_phenom_jobs.py --max-companies 60` | 20 min | no | yes |
| 02:00 | ADP pull | `scheduled_adp.sh` (pull part) | `ADP/01_Pull_Jobs/pull_adp_jobs.py --max-pages 10 --max-sites 120` | - | no | yes |
| 03:00 | Breezy pull | `scheduled_breezy.sh` (pull part) | `BreezyHR/01_Pull_Jobs/pull_breezy_jobs.py --max-pages 40` | - | no | yes |
| 04:30 | Workday pull | `scheduled_ats_pull.sh` | `Workday/00_Pull_New_Jobs/pull_new_jobs.py` | 41 min | no | yes |
| 12:30 | Job portals apply | `scheduled_portals.sh` | `JobPortals/apply_portal.py <portal> --live --minutes M` | 28 min | no | yes (portal logins) |
| 13:30 | Workday apply | `scheduled_ats.sh` | `Workday/00_Run_Full_Pipeline/run_full_pipeline.py --max N --per-site P`, 30 min hard stop | 121 min | **yes** | yes |
| 17:35 | ADP follow-up + apply | `scheduled_adp.sh` | `followup_incomplete.py --days 3 --live --hard-stop-minutes 15` then `apply_adp_job.py --links-file data/links_pulled.txt --max N --live --hard-stop-minutes M` | 57 min | **yes** | apply yes; follow-up stays on the Mac |
| 18:00 | Breezy apply | `scheduled_breezy.sh` | `BreezyHR/02_Apply_Jobs/apply_breezy_job.py --links-file data/links_pulled.txt --max N --live --hard-stop-minutes 30` | 73 min | no | yes (verify stays on the Mac) |
| 18:40 | Guest ATS apply | `scheduled_guest_ats.sh apply 30` | `apply_<ats>_job.py --links-file ... --live`, one ATS after another, 30 min in total | 20 min | no | yes |

Run the Python commands from the folder each wrapper `cd`s into (read the wrapper). `MAX_JOBS` and the other values are set at the top of each wrapper.

**Order of the move:** keep each Mac schedule on until that job has had one good run on the laptop. Then Sandeep disables it on the Mac (moves the plist to `~/Library/LaunchAgents/_disabled`). Never run the same apply job on both machines, or the same jobs get applied to twice.

---

## 7. Porting the wrappers (for the agent)

For each wrapper, write a PowerShell script `C:\Claudes\ATS\launchers\<name>.ps1` that does what the zsh version does:
1. **Preflight** (`preflight.sh`): wait for internet (retry for a few minutes), skip the run if the browser it needs is already in use, and skip while `MOBILE_DATA_RUN.flag` exists (on the Mac the flag file reserves the network for an on-demand run).
2. **One job at a time**: if another ATS job is running (the `pgrep` lists in each wrapper), wait in 60 s steps, up to the wrapper's limit, then skip with a Telegram status line.
3. **Hard stop** (`hard_stop.sh`): a watchdog that stops the Python process tree after N minutes (`Stop-Process` on the child and its browsers). Most apply scripts also take `--hard-stop-minutes`.
4. Run the Python commands with the venv's `python.exe -u`. Write the output to `logs\<job>\<yyyyMMdd_HHmmss>.log`.
5. At the end, send the "submitted / failed" counts (`job_counts.py <run_start> data/apply_results.jsonl`) through `shared.common.notify`.

Task Scheduler for each job:
- Trigger daily at the chosen time.
- "Run only when user is logged on" (the browsers need a desktop).
- "Do not start a new instance" if it is already running.
- "Stop the task if it runs longer than" the hard stop plus 15 min.
- "Wake the computer to run this task" on.

---

## 8. Windows 10 laptop settings

- Power: plugged in, **Sleep: Never**, **Closing the lid: Do nothing**. Screen off is fine.
- Windows Update: set **active hours** to cover the run window, and pause updates during the first weeks so a restart does not kill a run.
- Stay signed in to Windows; the scheduled tasks need the desktop session.
- Leave antivirus on. If Defender blocks Playwright's browsers, add an exclusion only for `C:\Claudes\ATS` and `%LOCALAPPDATA%\ms-playwright`.
- Windows 10 support has ended, so keep Chrome, Firefox and Python updated.
- **First login on each portal:** browser profiles were not copied. Run each apply script once by hand, sign in in the browser it opens, and let the profile be saved. Count sign-ins: at most 4 per site per hour (section 9).

---

## 9. Human-speed rules (must hold on the laptop too)

A job site has already blocked the home network once ("Too many attempts were detected from this network"). The laptop and the Mac share that network, so these limits apply to both machines **together**:
- 60-150 s between applications, posts or messages.
- 6-15 s between page loads or API reads.
- 3-7 s after each form step; 0.6-1.8 s pause before clicks.
- Type key by key, 60-140 ms per key.
- No parallel requests to the same site. One browser, one activity at a time, across **both** machines (do not schedule the laptop and the Mac against the same ATS at the same time).
- Sign-in, sign-up and one-time-code requests: at most 4 per site per hour, debugging included. Reuse sessions.
- On "too many attempts", HTTP 429 or a block page: stop all activity to that site, wait at least 45 minutes, then retry once. Never work around a block.

The pacing is built into the Python code (`shared/human.py`). Do not lower the delays when porting.

---

## 10. Results back to the Mac

ADP follow-up and Breezy verify stay on the Mac and read `ADP/data/apply_results.jsonl` and `BreezyHR/data/apply_results.jsonl`. After laptop runs, copy these files (and `data/ats_workday.db` if Workday moves) back to the Mac via Google Drive, or have the agent set up a sync folder. Copy only when no job is running on either side, and never let both machines write the same database at once.

---

## 11. Checklist for the agent

- [ ] Python, Chrome, Firefox installed; venv and packages installed; Playwright browsers installed
- [ ] Mac paths fixed (section 3); `ntfy_gate.py` works on Windows with the new bot
- [ ] `email_config729.json` paths fixed; one Workday or ADP verification code read on the laptop
- [ ] One test run of each moving job by hand, with a fresh portal login
- [ ] PowerShell wrappers with preflight, one-job-at-a-time, hard stop and logging
- [ ] Task Scheduler entries; power and update settings
- [ ] Sandeep disables each Mac schedule after its first good laptop run
