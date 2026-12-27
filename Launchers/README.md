# Launchers: the scheduled jobs on the MacBook
Every scheduled job on this Mac starts from here. launchd opens a helper `.command` in Terminal (Terminal can read the
Seagate disk, background jobs cannot). The helper runs one `scheduled_*.sh`. The script waits until no other automation
is running (one automation at a time), runs the project, and writes one log in `logs/`.
Also here: the daily failure report, the half-hourly status script and the Naukri first-login helpers.
Last updated: 2026-12-14.
## How a scheduled run works
1. launchd (`~/Library/LaunchAgents/com.sandeep.*.plist`, times are IST, the Mac clock) runs `open -a <helper>.command`.
2. The helper runs `scheduled_<name>.sh [args]`, then closes its own Terminal window (2026-12-12: no "[Process completed]" windows left behind).
3. The script writes a header line `================ <date time> ...` in `logs/scheduled_<name>.log`, then runs `busy()`:
   a list of `pgrep -f` checks, one per automation. While one matches, it logs "waiting: <job> is running..." every 15 min.
4. After the maximum wait it logs `SKIPPED` and exits (most also send one alert; the response handler skips quietly).
5. Then it runs the project with `caffeinate`, with a hard stop where the job has one, and logs `finished, exit <code>`.
6. If an Instagram event campaign (Karwaan) is running, the script logs "not run today" and exits (user 2026-12-12, that day only).
Human speed (`Claudes/AGENTS.md` section 3) is built into the Python scripts (`ATS/shared/human.py`), not into these shell scripts.
## Scheduled jobs
19 Dec 2026 20:55: all regular schedules are running again (the 19-Dec pause for the Telegram cleanup is over).
Still off on purpose: RCS, InternSafar tweets 06:00 / 12:30 (MP replies not approved).
ONE-TIME 18 Dec 13:00 (the free RCS slot): `scheduled_telegram_cleanup.sh 180` = long Telegram "joined Telegram"
cleanup, 180 min (launchd `com.sandeep.telegram.cleanup.long.once`, removes itself). The daily 22:00 run stays 10 min.
RCS STOPPED 17 Dec 22:44 (user): phone 1 + phone 2 schedules unloaded, `rcs_watchdog.sh` off (keep files in
`rcs_keep_running/stopped_20261217`). The RCS cleanup 06:30 stays loaded (skips until 20 Dec).

20 Dec 2026 (user): ATS apply runs have a 30-min hard stop (Workday 13:30 via hard_stop.sh, ADP 17:35 APPLY_MINUTES=30
incl. 15-min follow-up, Breezy 18:00, guest ATS apply 30 min and moved 19:45 -> 18:40). Extra Instagram comment runs
(same script, both accounts): 14:05 "6 0 15:25" (com.sandeep.instagram.college.daily1405) and 19:15 "7 0 21:10"
(com.sandeep.instagram.college.daily1915), next to 05:20 and 22:30.

| Script | Time (IST) | What it runs | Waits for (busy check) | Max wait | Log in `logs/` | Helper `.command` (in `~/Downloads/Claudes/helper_scripts/`) |
|---|---|---|---|---|---|---|
| `scheduled_guest_ats.sh pull 45` | 01:00 | `ATS/shared/pull_guest_jobs.py` for Teamtailor / Zoho / Manatal (150 companies each), `Phenom/01_Pull_Jobs` (60 companies) | Workday, ADP, Breezy, Naukri, LinkedIn, Instagram, job-portal run | 60 min | `scheduled_guest_ats.log` | `guest_ats_pull_scheduled_daily0100.command` |
| `scheduled_adp.sh pull 15` | 02:00 | `ADP/01_Pull_Jobs/pull_adp_jobs.py` (10 pages, 120 sites) | Twitter, LinkedIn, Naukri, Workday, ATS pull, Breezy, guest-form ATS, Instagram event | 60 min | `scheduled_adp.log` | `adp_pull_scheduled_daily0200.command` |
| `scheduled_breezy.sh pull 60` | 03:00 | `BreezyHR/01_Pull_Jobs/pull_breezy_jobs.py` | Twitter, LinkedIn, Naukri, Workday, ATS pull, ADP, guest-form ATS, Instagram event | 120 min | `scheduled_breezy.log` | `breezy_pull_scheduled_daily0300.command` |
| `scheduled_ats_pull.sh` | 04:30 | `Workday/00_Pull_New_Jobs/pull_new_jobs.py` (applies to nothing), 45 min hard stop | does not wait: skips if a Workday run or pull is already running | none | `scheduled_ats_pull.log` | `ats_pull_scheduled_daily0430.command` |
| `scheduled_instagram.sh 10 0` | 05:20 | Instagram college comments (jain35 Firefox, internsafar2026 Edge); DM part off | the night jobs: Workday, ADP, Breezy, guest ATS, portals, Naukri, LinkedIn, Twitter, ATS pull | until its deadline | `scheduled_instagram.log` | `instagram_scheduled_daily0520.command` |
| `scheduled_twitter.sh 06:00` | 06:00 | `Twitter_Campaigns/.../run_other_states_campaign.py` (one cycle of tweets) | LinkedIn, Naukri, another Twitter run, Instagram event | 120 min | `scheduled_twitter.log` | `twitter_scheduled_daily0600.command` |
| LinkedIn Easy Apply (no script here) | 07:00 | `Firefox LinkedIn_JobsAutomation_Sandeep_79/src/run_double_prove_cycles.sh` | it waits for Instagram itself | - | its own dated logs in that project | `linkedin_scheduled_daily0700.command` |
| `scheduled_naukri.sh sandeep` | 08:30 | `Naukri_Automation_37` launcher (jain35 profile) | LinkedIn, other Naukri, Instagram, Workday, ADP, Breezy, guest ATS, portals, Inbox Hiring | 180 min | `scheduled_sandeep.log` | `naukri_scheduled_sandeep.command` |
| `scheduled_email_actions.sh` | 08:00 and 20:30 | `ATS/EmailActions/check_email_actions.py`, then `ATS/shared/ask_user.py --scan-results --scan-email --hours 24` | Workday, ADP, Breezy, guest-form ATS, another email check, Inbox Hiring, Instagram event | 90 min | `scheduled_email_actions.log` | `email_actions_scheduled_twicedaily.command` |
| `scheduled_naukri.sh gomathy` | 10:30 | `Chrome Gomathy_72` Naukri launcher | same as Sandeep's Naukri run | 180 min | `scheduled_gomathy.log` | `naukri_scheduled_gomathy.command` |
| `scheduled_portals.sh 20` | 12:30 | `ATS/JobPortals/apply_portal.py` for NaukriGulf (9 min), Hiredly (6), Bayt (5); 20 min hard stop | Instagram, LinkedIn, Naukri, Workday, ADP, Breezy, another portal run | 60 min | `scheduled_portals.log` | `jobportals_scheduled_daily1230.command` |
| `scheduled_twitter.sh 12:30` | 12:30 | same as the 06:00 run (continues from the campaign DB) | same as the 06:00 run | 120 min | `scheduled_twitter.log` | `twitter_scheduled_daily1230.command` |
| `scheduled_ats.sh` | 13:30 | `Workday/00_Run_Full_Pipeline/run_full_pipeline.py` (up to 200 jobs, 10 per company) | Twitter, LinkedIn, Naukri, ATS pull, ADP, another ATS run, Instagram event | 120 min | `scheduled_ats.log` | `ats_scheduled_daily1330.command` |
| `scheduled_naukri.sh milind` | 15:30 | `Milind_62` Naukri launcher | same as Sandeep's Naukri run | 180 min | `scheduled_milind.log` | `naukri_scheduled_milind.command` |
| `scheduled_inbox_hiring.sh` | 21:15 | `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68/src/Zinbox_hiring_suite.py`, 60 min hard stop, then closes the Edge scrape window | Instagram, LinkedIn, Naukri, Workday, ADP, Breezy, guest ATS, portals, email check, another Inbox Hiring run | 180 min | `scheduled_inbox_hiring.log` | `inbox_hiring_scheduled_daily1630.command` |
| `scheduled_adp.sh apply 15` | 17:35 | `ADP/03_Followup_Incomplete` (45 min), then `ADP/02_Apply_Jobs/apply_adp_job.py` in the time left; 80 min in total | same as the ADP pull | 60 min | `scheduled_adp.log` | `adp_apply_scheduled_daily1735.command` |
| `scheduled_breezy.sh apply 60` | 18:00 | `BreezyHR/02_Apply_Jobs/apply_breezy_job.py` (165 min hard stop), then `03_Verify_Applications/verify_breezy_applications.py --days 3` | same as the Breezy pull | 120 min | `scheduled_breezy.log` | `breezy_apply_scheduled_daily1800.command` |
| `scheduled_guest_ats.sh apply 75` | 19:45 | `apply_phenom/teamtailor/manatal/zoho_job.py` one after another, 75 min in total, 10 jobs each | Workday, ADP, Breezy, Naukri, LinkedIn, Instagram, job-portal run | 60 min | `scheduled_guest_ats.log` | `guest_ats_apply_scheduled_daily1945.command` |
| `scheduled_naukri_external.sh 40` | 00:15 | `ATS/JobPortals/naukri_external_links.py --max 40 --days 30`, `collect_portal_links.py --per-board 12`, `route_external_links.py` | Instagram, Naukri, LinkedIn, Workday, ADP, Breezy, portals, guest ATS | 90 min | `scheduled_naukri_external.log` | `naukri_external_scheduled_daily0015.command` |
| `cleanup_caches_daily.sh` | daily 04:00 and 15:00 (2nd run for profiles that were open at 04:00) | `cleanup_caches.py`: cache / temp cleanup of every project folder on both disks (browser caches only; logins kept); open browser profiles skipped; `--dry-run`, `--folder PATH` | - | - | `scheduled_cleanup_caches.log`, details `cleanup_caches.log` | `cleanup_caches_daily0400.command` |
| `scheduled_rcs_phone2.sh` | 08:15, 13:15, 18:15 (TRIAL: together with phone 1, 15 min later) | `Mumbai_Colleges_RCS/rcs_sender_mumbai_colleges.py --live --sender 2 --campaign gpt_guru_2027 --limit 100 --hard-stop-minutes 195`: GPT GURU image from phone 8275472153 (Edge) | its own previous run only, Instagram event | 10 min, then skips | `scheduled_rcs_phone2.log` | `rcs_phone2_scheduled_3xdaily.command` |
| `scheduled_archive_job_mails.sh` | daily 21:30 | `ATS/ResponseHandler/archive_confirmations.py --days 3`: label `ApplicationReceived` + archive "received" / "rejected" job mails (AI check) | ADP, Breezy verifier, email check, response handler / reply check, Inbox Hiring | 60 min, then skips | `scheduled_archive_job_mails.log` | `archive_job_mails_daily2130.command` |
| `scheduled_msedcl_tweet.sh` | daily 22:15 (first run 16 Dec 2026) | `Twitter_Campaigns/Python_Scripts/post_msedcl_complaint.py`: MSEDCL complaint tweet, then the PMC Hadapsar-roads tweet 60-150 s later, from @AppKiAawaz (Brave, port 9230) | Instagram, Twitter, LinkedIn, Naukri, Workday, ADP, Breezy, portals, guest ATS, Telegram cleanup, Inbox Hiring, RCS | 60 min, then skips | `scheduled_msedcl_tweet.log` | `msedcl_tweet_daily2215.command` |
| `scheduled_email_reply_needed.sh` | daily 21:05 | `ATS/ResponseHandler/email_reply_needed.py --days 3`: one Telegram listing job mails that need an email reply (not a portal) | ADP, Breezy verifier, email check, response handler, Inbox Hiring, Instagram event | 60 min, then skips quietly | `scheduled_email_reply_needed.log` | `email_reply_needed_daily.command` |
| `scheduled_responses.sh` | every 2 hours at HH:10 (00:10 ... 22:10) | `ATS/ResponseHandler/handle_responses.py --hours 26` (the 20:10 run adds `--summary`) | Workday, ADP, Breezy verifier, email check, Inbox Hiring, another handler run, Instagram event | 60 min, then skips quietly | `scheduled_responses.log` | `responses_scheduled_every2h.command` |
## Reports and alert flush
| Script | Time (IST) | What | Log | Helper |
|---|---|---|---|---|
| `daily_failure_report.py` | 09:00 | Reads every scheduled log of the last 24 h and lists failures only (never successes). Two Telegrams per day (2026-12-15): "MAJOR failures (24 h)" (the whole run failed: did not start, crashed, browser died, blocked, non-zero exit, a portal with 0 applied) and "Minor failures (24 h)" (single items: one application / college / step); each only when it has something, one "Failures (24 h): none" when nothing failed. Full report in `logs/failure_reports/failures_<date>_<time>.txt`. | `daily_failure_report.log` | `failure_report_scheduled_daily0900.command` |
| alert flush: `Claudes/shared/ntfy_gate.py` | every hour at :40 | Sends the queued alerts as one combined Telegram message if the 2-hour window is free (see `Claudes/shared/README.md`). | `ntfy_queue_flush.log` | `ntfy_queue_flush_hourly.command` |
| `half_hourly_status.py` | plist says minute 0 of every hour | Applications today per channel, what is running now, and the note in `status_note.txt`. Alerts go through the same gate, so most are dropped. | `half_hourly_status.log` | `half_hourly_status.command` |
| WhatsApp new-message check | 00:05, 02:05 ... 22:05 | `WhatsApp_New_Message_Alerts/Check_WhatsApp_New_Messages.command` | `scheduled_whatsapp_alerts.log` | `whatsapp_alert_scheduled_hourly.command` |
How the failure report finds the run: each plist gives the scheduled times; a run counts as scheduled when its log header
appears within 20 minutes after one (LinkedIn: within 150 minutes after 07:00). Runs started by hand are ignored. A time
with no header is reported as "did not start". Identical failure lines are grouped with a count.
## Files
| Path | What |
|---|---|
| `scheduled_*.sh` | the 13 scheduled scripts above (some take `pull` / `apply` or a name as the first argument) |
| `scheduled_*.sh.bak_YYYYMMDD*` | backups before each change; not used |
| `daily_failure_report.py`, `half_hourly_status.py` | reports (above) |
| `Naukri_Gomathy_Chrome_72_fallback.command`, `Naukri_Gomathy_Firefox_72.command`, `Naukri_Sandeep_Firefox_37.command` | manual Naukri launchers (first login / fallback) |
| `status_note.txt` | one-line work note that `half_hourly_status.py` adds to its message |
| `logs/` | one log per scheduled script, plus `logs/failure_reports/` |
| `~/Library/LaunchAgents/com.sandeep.*.plist` | the schedule (25 plists); `com.sandeep.keepawake.onac.plist` runs `caffeinate -s` |
| `~/Library/LaunchAgents/_disabled/com.sandeep.instagram.dm.daily2100.plist` | the stopped 21:00 Instagram DM run |
## Usage
```
/bin/zsh /Volumes/Seagate/Launchers/scheduled_portals.sh 20          # total minutes
/bin/zsh /Volumes/Seagate/Launchers/scheduled_adp.sh pull 15         # pull | apply, max jobs
/bin/zsh /Volumes/Seagate/Launchers/scheduled_breezy.sh apply 60     # pull | apply | all, max jobs
/bin/zsh /Volumes/Seagate/Launchers/scheduled_guest_ats.sh apply 75  # pull | apply, minutes
/bin/zsh /Volumes/Seagate/Launchers/scheduled_naukri.sh sandeep      # sandeep | gomathy | milind
/bin/zsh /Volumes/Seagate/Launchers/scheduled_instagram.sh 10 0      # comments_each, dms, optional deadline HH:MM
/bin/zsh /Volumes/Seagate/Launchers/scheduled_twitter.sh 06:00       # label for the log
/bin/zsh /Volumes/Seagate/Launchers/scheduled_naukri_external.sh 40  # max jobs
python3 /Volumes/Seagate/Launchers/daily_failure_report.py --hours 24 --dry-run   # print only, no alert
```
A hand run touches the real sites at human speed. Prefer reading `logs/` first.
## History
- 2026-12-06: first Naukri launchers (Sandeep, Gomathy).
- 2026-12-08: ATS (Workday) pull and run scripts.
- 2026-12-10: Instagram split into 05:20 comments and 21:00 DMs; job-portals run (20 min hard stop).
- 2026-12-11: daily failure report built (failures only, scheduled runs only); Naukri external-links run; one alert per day.
- 2026-12-15: failure report split into two consolidated Telegrams, MAJOR and Minor (`MAJOR_RE`); rule-based skips no longer listed; `scheduled_email_reply_needed.sh` (21:05) added.
- 2026-12-12: Instagram DM project stopped (21:00 plist moved to `_disabled`); every helper closes its own Terminal window;
  Karwaan Instagram campaign pause added to every script; response handler and email-action questions (`ask_user.py`) added.
- 2026-12-13: `scheduled_responses.sh` (every 2 hours) added; the alert gate stopped ntfy completely (Telegram only).
## Open
- Inbox Hiring Emailer has not completed a scheduled run yet: 2026-12-12 21:15 not run (Karwaan campaign), 2026-12-13 21:15
  skipped after waiting 180 min for the Workday / ADP / Breezy runs. Check `logs/scheduled_inbox_hiring.log`.
- `half_hourly_status.py` and the failure report still call `C.notify`, which now only goes to Telegram; the file names
  still say "ntfy" and "half hourly" although the plist runs it hourly.
- The `scheduled_*.sh` busy lists are copied into each script; a new automation must be added to every list.

- 2026-12-14: Inbox Hiring Emailer moved from 16:30 to 21:15 (it waited 180 min behind Workday / ADP / Breezy and was
  skipped every day). Job portals: 30 min (NaukriGulf 10, Bayt 8, Hiredly 8).

- 2026-12-16: `scheduled_naukri.sh` runs Milind and Gomathy every other day (`ALTERNATE_DAYS`; days counted from 1970, both ran 16 Dec -> 18, 20 Dec ...). Sandeep stays daily. launchd stays daily; skipped days log "not run: ... every other day".

- 2026-12-17: Milind and Gomathy share the 15:30 slot and ALTERNATE (Gomathy 17 Dec, Milind 18 Dec, ...); the Gomathy plist (label `naukri.gomathy.daily1030`) now starts at 15:30. On the other person's day the wrapper logs "not run: today is <other>'s day". The failure report reads the off day as a run (header written first), not as "did not start".
- 2026-12-17: Milind's run has a 75-min hard stop (`HARD_STOP_MIN` in scheduled_naukri.sh): the run and everything it started are stopped, its Firefox profile is closed, the summary email still goes out. Was ~3 h 10 min (pushed the 17:35 ADP run out).
- 2026-12-17: Gomathy gets the same 75-min hard stop as Milind (`HARD_STOP_MIN`, milind|gomathy).
- 2026-12-17: the Sandeep / jain35 run (08:30) gets the 75-min hard stop too (was ~2 h 10 min, 08:30-10:41).
- 2026-12-17 (later): hard stops now Milind 60 min, Gomathy 60 min, Sandeep / jain35 75 min.

## Leftover browser drivers (2026-12-26)
`preflight.sh` stops every geckodriver / chromedriver / msedgedriver whose parent is launchd (pid 1) at the start of
each scheduled job (`pf_reap_orphan_drivers`): the script that started it has ended. A running script's driver has that
script as its parent and is not touched. First run 26 Dec 12:50: 9 leftovers from 22-25 Dec stopped.
