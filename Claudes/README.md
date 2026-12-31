# Claudes: central directory (start here)

**Commands to run any project by hand: [`COMMANDS.md`](COMMANDS.md)** (user 2026-12-26) - update it in the same step as this file.

Sandeep's MacBook automations: job applications (LinkedIn, Naukri, job portals, company career sites), Instagram and
Twitter college campaigns, email campaigns, scrapers, alerts. This file says **which project does what and where it is**.
Each project folder has its own README with full details (all written by 2026-12-14).

Last updated: 2026-12-14.

## 1. Where things live

| Place | What is there |
|---|---|
| `/Volumes/Seagate/Claudes/` (this folder, Seagate disk) | All live automation projects (job applications, Instagram, LinkedIn, Naukri, Twitter, WhatsApp alerts), shared code and browser profiles |
| `/Volumes/Seagate/TASKS.md` | The task list / pipeline: new requests are queued here while other work continues |
| `/Volumes/Seagate/Launchers/` (README there) | The scheduled run scripts (`scheduled_*.sh`), their logs (`logs/`), the daily failure report |
| `~/Library/LaunchAgents/com.sandeep.*.plist` | The schedules (launchd). Stopped ones: `~/Library/LaunchAgents/_disabled/` |
| `~/Downloads/Claudes/helper_scripts/` | The small `.command` files launchd opens in Terminal (one per schedule) |
| `~/Downloads/Claudes/` (MacBook disk) | Email campaigns (`elasticmail`), CRM databases, scrapers, older Windows-era projects, Telegram token / chat id files |
| `~/Downloads/Claudes/SCRAPE_MAP.md` | Index of the scraper projects |
| `~/Downloads/Claudes/README/databases_master_list.md` | Master list of SQLite databases and email-campaign send status (Sep 2026) |

## 2. "I want to ..." -> which project

| I want to ... | Project | How |
|---|---|---|
| Apply to LinkedIn Easy Apply jobs | `LinkedIn_JobsAutomation` | 3 waves: 03:10, 10:45, 18:30 (23:50 wave stopped 27 Dec, user) (+ 2 likes at 03:42) |
| Apply on Naukri (Sandeep / Gomathy / Milind) | `Naukri_Automation_37`, `Chrome Gomathy_72`, `Milind_62` | Windows laptop (not on the Mac since 27 Dec) |
| Apply on company career sites (ATS) | `ATS/` (see `ATS/ATS_RESEARCH_README.md`) | moved to the Windows 10 laptop 2026-12-25 (not scheduled on the Mac); setup: `/Volumes/Seagate/README_WINDOWS.md` |
| Apply on job portals (NaukriGulf, Hiredly, Bayt) | `ATS/JobPortals` | Windows laptop (not on the Mac) |
| Apply to Naukri jobs that link to a company site | `ATS/JobPortals` (`naukri_external_links.py`) | Windows laptop (not on the Mac) |
| Email recruiters who post "hiring" on LinkedIn | `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` (+ `_archived_hiring_emailers`) | scheduled 10:30 |
| See which emails need my reply | `ATS/EmailActions` | scheduled 08:00 / 20:30 |
| Handle replies to my job applications (interview / recruiter drafts in Gmail, questionnaires, rejections) | `ATS/ResponseHandler` (README there) | every 2 hours at :10, summary 20:10 |
| Get questions only I can answer (Telegram + email) | `ATS/shared/ask_user.py` | runs after the email check |
| Comment on college Instagram posts (competition campaign) | `Instagram_College_Comments` | scheduled 00:50-03:05, 03:55-08:25, 09:12, 16:55, 19:10, 20:05 (Mon-Sat) (GPT Guru, both accounts); 21:30 Suneel Agarwal campaign (@jain35) |
| Run an Instagram event campaign for one city | `Instagram_College_Comments` -> `launchers/Run_Event_Campaign.command` | on request only (ask the agent) |
| Delete one of our Instagram comments | `Instagram_College_Comments/src/delete_my_comment.py` | by hand |
| Post certificates (one image per post) on Instagram @internsafar2026 | `Instagram_Certificates`: put images in `input/`, double-click `Post_Certificates.command` (README there) | on demand only |
| Make posters / certificates / decks / documents with Kimi (NVIDIA) or DeepSeek; CadraThon poster designs | `KimiStudio` (README_MAC.md there; `source .venv/bin/activate` first) | by hand |
| Like / comment on Instagram (jain35) | `Instagram_Automation`, `Excis` | by hand (launchers) |
| Tweet college campaigns (InternSafar) | `Twitter_Campaigns` | weekly, Mondays 12:16 (+ MP replies 06:00 / 13:50, 1 reply, alternate days) |
| Email employers / colleges (InternSafari, GCC) | `~/Downloads/Claudes/elasticmail` (see its `README_FOLDERS.txt`) | by hand, batch launchers |
| Partnership / investor outreach pipeline | `~/Downloads/Claudes/investment` (README there) | by hand |
| Find investors for my startup (VCs, angels, seed funds, accelerators, 46 countries) | `~/Downloads/Claudes/elasticmail/investor_scrape` (README there); list: `investors_outreach.csv` | by hand, long run |
| Send RCS messages (Google Messages) to India colleges, e.g. Bizathon | `Mumbai_Colleges_RCS` (README there) | stopped |
| Delete "<name> joined Telegram" chats | `Telegram_Joined_Cleanup` (README there) | daily 07:30, 10 min |
| Get WhatsApp "new message" alerts | `Mumbai_Colleges_RCS` | PlacementHub RCS campaigns to college TPO phones via Google Messages for Web (7249072620); text, then poster | live: 3 runs a day x 100 (since 2026-12-14) | yes |
| `Telegram_Joined_Cleanup` | Deletes chats that only say "<name> joined Telegram" (Telegram Web, own Firefox 2834) | live: daily 22:00 (since 2026-12-14) | yes |
| `WhatsApp_New_Message_Alerts` | every 2 hours |
| Get alerts (Telegram only; ntfy stopped 2026-12-13) | `shared/ntfy_gate.py` | used by every script |
| Delete the messages in the Telegram status-bot chat (@SandeepMacbot) | `Telegram_Bot_Cleanup` (README there): daily 09:30 deletes messages older than 24 h (`clear_old_messages.py`); by hand `python3 clear_bot_chat.py` (everything < 48 h). Older than 48 h: bot chat -> menu -> Clear history | daily 09:30 + by hand |
| See what failed in scheduled runs | `/Volumes/Seagate/Launchers/daily_failure_report.py` | 09:00 daily |
| Back up the whole Seagate disk to GitHub (csgorama-ai/test, public; no keys / passwords) | `/Volumes/Seagate/Launchers/github_backup` (README there); by hand: `Backup_Seagate_to_GitHub.command` | daily 11:00 |
| Find lawyers' contact details (Pune etc.) | `Lawyer_Contacts_India` | by hand (parked) |

## 2a. On demand on MOBILE DATA (Google searches for LinkedIn posts) - ask the agent by these names
Rule (user 2026-12-24): Google blocks the home Wi-Fi IP, so the projects that search Google for LinkedIn posts run ONLY
on demand, after Sandeep switches the computer to MOBILE DATA (phone hotspot; its IP changes often, fewer blocks).
Never scheduled. Start it any time 19:00-22:00 (user 30 Dec): the jobs due from then until midnight are postponed by 45 min (today only; dynamic rescheduling, `Launchers/campus_reschedule.py`); hard stop 60 min; the launcher switches the Wi-Fi to the hotspot and back itself - this window is kept free of other heavy jobs. Everything else stays on the
home Wi-Fi. Switch back to Wi-Fi when the run is done.

| Name (say this to the agent) | Project | Where | How to run |
|---|---|---|---|
| **Campus Script** | `Campus_Hiring_Drive_LinkedIn` - 8 Google searches for campus / TPO LinkedIn posts -> posts -> college / TPO contacts -> clean CSV on Telegram (also the input of the WhatsApp sender) | this Mac | double-click `/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/Run_Campus_Script_OnDemand.command` (shows network + public IP, 10 s to cancel, hard stop 75 min, start before 22:45); log `/Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log` |
| **LinkedIn Job Search** | Google searches for LinkedIn job / hiring posts (also hit by Google blocks) | **not set up on this Mac yet** - the project is still on the Windows PC; Sandeep will share it | placeholder: folder, launcher and log are added here once the project is on this Mac (same rules: on demand, mobile data, 19:00-24:00) |

## 3. Project directory

### Job applications
| Project | What it does | Status | README |
|---|---|---|---|
| `LinkedIn_JobsAutomation` | LinkedIn Easy Apply for Sandeep (Firefox, Marionette 2828); 18-minute waves | live, 07:00 | yes |
| `Naukri_Automation_37` | Naukri auto-apply for Sandeep (jain35), Firefox 2828, AI chatbot answers | moved to the Windows laptop 27 Dec (not scheduled on the Mac) | yes |
| `Chrome Gomathy_72` | Naukri auto-apply for Gomathy, Firefox 2829 (Chrome fallback) | moved to the Windows laptop 27 Dec (not scheduled on the Mac) | yes |
| `Chrome Amatullah_73` | Naukri auto-apply for Amatullah | not scheduled on the Mac | yes |
| `Milind_62` | Naukri auto-apply for Milind Bhore (HR leadership), Firefox 2832; report email to Milind | moved to the Windows laptop 27 Dec (not scheduled on the Mac) | yes (Windows text, to update) |
| `Naukri_Scripts_70_71` | Windows .bat suites only (reference) | not used on the Mac | no |
| `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` | Reads "Jobs" emails in jainsandeep729 Gmail, opens the LinkedIn posts logged-out (Edge), emails CV applications (Gmail / Brevo) | live, 21:15 (was 16:30; ported 2026-12-12) | AGENTS.md only |
| `_archived_hiring_emailers` | `Zhiring_*` modules + settings used by the Inbox Hiring Emailer | support code | no |
| `LinkedIn_Hiring_Post_Emailer` | output folder (`generated_cvs`) of the hiring emailer | support | no |
| `Job_Application_FAQs` | CV docx + Gmail app-password file used by the emailers | support (secrets) | no |
| `ATS/` | Company career-site applications; one subfolder per ATS | see below | `ATS/ATS_RESEARCH_README.md` |

### ATS/ subfolders
| Subfolder | What it does | Status |
|---|---|---|
| `Workday` | Pull jobs + apply on myworkdayjobs sites | live: pull 04:30, apply 13:30 |
| `ADP` | Pull + apply on myjobs.adp.com; `03_Followup_Incomplete` finishes "Additional Information Needed" applications | live: pull 02:00, apply + follow-up 17:35 |
| `BreezyHR` | Pull + apply on *.breezy.hr; `03_Verify_Applications` enters the emailed 4-digit codes | live: pull 03:00, apply 18:00 (165-min hard stop) |
| `Phenom` | Pull + apply on Phenom career sites (Cisco, Mastercard, Godrej, Thermo Fisher ...) | live since 2026-12-12, in the guest ATS run |
| `Teamtailor`, `Manatal`, `ZohoRecruit` | Guest-form apply (no account) | live: pull 01:00, apply 19:45 (guest ATS run, 75 min) |
| `JobPortals` | NaukriGulf, Hiredly, Bayt apply; Naukri external links; Europe board link collector + router | moved to the Windows 10 laptop (25 Dec); not scheduled on the Mac |
| `EmailActions` | Human emails that still need a reply (jainsandeep729) | live: 08:00, 20:30 |
| `ResponseHandler` | Job-application replies: sorts them, saves reply drafts in Gmail (never sends), one combined alert per run, tracker `data/responses.db`; daily "Email reply needed" Telegram (`email_reply_needed.py`) | live: every 2 hours at :10 (since 2026-12-13); reply-needed 21:05 (since 2026-12-14) |
| `shared` | Common code: answers (`guest_answers.py`), human pace (`human.py`), DeepSeek (`llm_answer.py`), Gmail codes (`otp.py`), questions for Sandeep (`ask_user.py`), guest-job pull (`pull_guest_jobs.py`), notify (`common.py`) | support |
| `config`, `CV`, `data` | Applicant profile, answer rules, search terms, human-pace settings; CV; Workday DB + credentials | support (secrets) |
| `Survey` | Probes used for the ATS captcha research | research |
| `SuccessFactors`, `OracleRecruiting`, `Workable`, `SmartRecruiters`, `Greenhouse`, `Lever`, `iCIMS`, `Keka`, `Darwinbox`, `UKG` | Excluded / parked / blocked (captcha, account or user decision); see `ATS_RESEARCH_README.md`, `*/EXCLUDED.txt` | not scheduled |
| `Eightfold` | Invisible captcha; one test submit still to do | pending |

### Instagram, Twitter, Facebook, WhatsApp
| Project | What it does | Status | README |
|---|---|---|---|
| `Instagram_College_Comments` | PlacementHub competition comments on college posts (jain35 Firefox + internsafar2026 Brave); event campaigns per city; DM campaign stopped 2026-12-12 | comments 00:50, 02:05, 04:15, 05:20; events on request | to write |
| `Instagram_Certificates` | Posts competition certificates from `input/` on @internsafar2026 (Brave 9227), fresh browser per post, max 10 per run; posted -> `processed/`, unclear -> `needs_check/`; captions set per event in the script | on demand (since 2026-12-20) | yes |
| `KimiStudio` | Kimi / DeepSeek design studio from the Windows PC: posters, certificates, standees, decks, documents; `retry_kimi.py` keeps asking Kimi for the CadraThon poster designs. Keys in `keys/`, fonts in `shared/fonts/` - both kept out of GitHub | set up 21 Dec 2026; by hand | `README_MAC.md` |
| `Campus_Hiring_Drive_LinkedIn` | 8 Google searches for LinkedIn "campus hiring drive" posts -> opens the posts -> college / TPO contacts CSV -> CSV on Telegram (Edge, own profile, port 9333) | ON DEMAND only, on mobile data ("Campus Script", section 2a; daily 16:35 schedule removed 24 Dec 2026) | `README_MAC.md` |
| `Instagram_Automation` | Like and comment on Instagram from jain35 (Firefox 2831) | by hand | yes |
| `Excis` | Instagram comments from jain35 for Excis (Firefox 2831) | by hand | yes |
| `Twitter_Campaigns` | InternSafar tweets to college / state handles (Firefox); daily complaints from @AppKiAawaz (Brave, since 2026-12-16): MSEDCL power rates, PMC Hadapsar station roads | InternSafar tweets weekly Mon 12:16, MP replies 06:00 / 13:50 on alternate days (@bangles65); complaints paused since 21 Dec | `README_MAC.md` |
| `CollegeXHandles`, `GovtEduSkillHandles` | Scraped X (Twitter) handles of colleges / govt education bodies | data | yes |
| `CollegeFacebookPages`, `FacebookComment` | College Facebook pages and Facebook commenting | data / older | yes |
| `Script_to_run_all_LinkedIn_Instagram_scripts` | Older LinkedIn/Instagram suite (comment rules, Zlinkedin modules used by Naukri gatekeeper) | support / older | readme.txt |
| `WhatsApp_New_Message_Alerts` | Checks WhatsApp for new messages, alerts through the gate | every 2 hours (even hours :05) | yes |
| `Whatsapp` | Older WhatsApp/RCS campaign tools | not used | no |
| `INSTAGRAM_README_MAC.md`, `Instagram_README_FOR_MACBOOK.md` (in this folder) | Notes from the Instagram move to the Mac | reference | - |

### Other projects on the Seagate disk
| Project | What it does | Status |
|---|---|---|
| `Lawyer_Contacts_India` | Advocates' email/phone from their own websites (city x specialty); 8 Pune lawyers so far | parked (search engines blocked; visible-browser version later) |
| `CRM/Configs` | `common_exclusions.db`: companies excluded / apply counts (used by Naukri gatekeepers) | support |
| `shared` | Alert gate `ntfy_gate.py` (+ queue, pause), shared Firefox profiles (e.g. `firefox_profile_jain35`) | support |
| `scripts` | `ig_human_pace.py`, `ig_mac_firefox.py`, `nvidia_llm.py` (shared helpers) | support |
| `keysai`, `nvidia_keys`, `nvidia keys2`, `json`, `Brevo` | API keys and mail configs (secrets; never commit or share) | support |
| `SmallNotFrequent` | One-off Instagram / tweet scripts | rarely used |

### Projects on the MacBook disk (`~/Downloads/Claudes/`)
| Project | What it does |
|---|---|
| `elasticmail` | Email campaigns by country: InternSafari hire-interns + college outreach (India, Pakistan, Bangladesh, Indonesia, Sri Lanka), GCC employer outreach (Gulf, Europe, UK/US sponsors, international), shared do-not-email + verify DBs. See `README_FOLDERS.txt` and each folder's `PURPOSE.txt` |
| `CRM` | Company and college databases (India, Gulf, Bangladesh, Indonesia, Pakistan) used by the email campaigns and Naukri |
| `investment` | Partnership scrape and email pipeline (15 industry verticals) |
| `elasticmail/investor_scrape` | Investor-only scrape for startup funding: 46 countries x 16 investor types, DeepSeek cleanup, own-site second pass, outreach list (`investors_outreach.csv`) |
| `Jobs` | Shared search modules + sponsor enrichment + outreach scrapers (GovData sponsors by country) |
| `zeroclone` | Email-format extraction and validation pipeline |
| `gmail_jainsandeep729` | Older LinkedIn hiring-post -> CV application pipeline (Gmail) |
| `InternComm`, `VITInternships` | InternSafari / PlacementHub internship mailings and student registration |
| `IASGovt`, `TPO`, `CollegePhoneNumbers` | Scrapers: govt officer contacts, placement contacts, college phone numbers |
| `ATS_JobApply_Sandeep` | Older Greenhouse-first ATS project (superseded by `ATS/` on the Seagate disk) |
| `Firefox LinkedIn_JobsAutomation_Sandeep_79`, `Naukri_Automation` | Windows-era copies (superseded by the Seagate projects) |
| `helper_scripts` | The launchd `.command` files + small one-off helpers |
| `ntfy` | ntfy notifier used by older scripts (routes through the shared gate) |
| `README` | Database master list (Sep 2026) |

## 4. Scheduled jobs (daily, IST) - the master list
Rule (user 2026-12-15): this table is the list of scheduled jobs. Whenever a schedule is added, changed, stopped or
removed, this table is updated in the same step, so the list is read here (no `launchctl` needed). Checked against
launchd: 2026-12-27 15:40 (40 loaded jobs, table rebuilt after the ATS move). Before that (2026-12-15) added: MSEDCL tweet 22:15, cache cleanup 04:00, Instagram evening 22:30, RCS phone 2 08:15 / 13:15 / 18:15, Gmail archive 21:30.

Evening window (user 2026-12-24, moved 2026-12-29 to 22:00-23:00; 19:00-22:00 is used for Instagram runs): 22:00-23:00 is kept for the on-demand Google-search projects on mobile data
(section 2a). Heavy jobs were moved out of it; the small checks still scheduled there (email check 20:30, reply needed
21:05, Gmail archive 21:30, responses / WhatsApp check every 2 h, hourly status / Telegram retry) and every other job
SKIP their run while `/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag` is set by a running on-demand launcher.

| Time (IST) | Job | Project / script | launchd label (`com.sandeep.` + ...) |
|---|---|---|---|
| 00:50 | Instagram college comments (GPT Guru), NIGHT RUN 1: 8 per account, stop 03:05 (27 Dec, user option C2: the 00:50 and 02:05 runs merged into one; @jain35 first half, @internsafar2026 the rest) | `Instagram_College_Comments` (`scheduled_instagram.sh 8 0 03:05`) | `instagram.college.daily2230` (runs 00:50) |
| 03:10 | LinkedIn Easy Apply WAVE 1 of 3 (~20 min, force-apply; with Naukri Gomathy / Milind, own Firefox; was 08:10, then 09:12 until 26 Dec) | `LinkedIn_JobsAutomation` (`src/run_single_wave.sh 1`) | `linkedin.easyapply.daily0700` (runs 03:10) |
| 03:42 | LinkedIn likes: at most 2 posts about investment / founders / builders / grants / startups / incubation / accelerators (random 1-2 search words; Easy Apply account), HARD STOP 5 min (was 05:12 until 27 Dec; waits for Easy Apply wave 1) | `LinkedIn_JobsAutomation` (`src/like_founder_posts.py`, `Launchers/scheduled_linkedin_likes.sh`) | `linkedin.likes.daily0315` (runs 03:42) |
| 03:50 | Telegram joined-chat cleanup (~2 min; was 04:11 until 27 Dec) | `Telegram_Joined_Cleanup` | `telegram.cleanup.daily2200` (runs 03:50) |
| 03:55 | Instagram college comments (GPT Guru), NIGHT RUN 2: 14 per account, stop 08:25 (27 Dec, user option C2: the 04:15 and 05:20 runs merged into one; @jain35 first half, @internsafar2026 the rest) | `Instagram_College_Comments` (`scheduled_instagram.sh 14 0 08:25`) | `instagram.college.daily1915` (runs 03:55) |
| 04:00 (Wednesdays) | WEEKLY cache / temporary-file cleanup (was daily 04:00 + 15:00 until 26 Dec), every project folder on BOTH disks (browser caches, `__pycache__`, `._*`, old `*.tmp`; never logins, databases, code). Also LOG cleanup (`cleanup_logs.py`, user 26 Dec): log files and log-folder screenshots older than 14 days deleted, growing logs over 5 MB cut to their last 2 MB | `/Volumes/Seagate/Launchers/cleanup_caches.py` (each folder: `Cleanup_Cache_Temp.command`) | `cleanup.caches.daily0400` (runs Wed 04:00) |
| 05:45 | Pumble team digest (5 open-action CSVs) | `PumbleDigest` | `pumble.digest.daily0545` |
| 08:00 | Email check + questions for Sandeep | `ATS/EmailActions`, `ATS/shared/ask_user.py` | `email.actions.twicedaily` |
| 09:00 | Failure report: MAJOR + Minor Telegrams | `/Volumes/Seagate/Launchers/daily_failure_report.py` | `failure.report.daily0900` |
| 09:05 | Browser performance report on Telegram (user 29 Dec): per browser (Firefox, Edge, Brave, Chrome) the runs of the last 24 h, how many OK, connection drops (Selenium lost the browser) and which jobs; reads logs only, no browser; hard stop 5 min | `/Volumes/Seagate/Launchers/browser_report_daily.py` | `browser.report.daily0905` |
| 09:12 | Instagram GPT Guru comments, extra daytime run (user 27 Dec): 5 per account, stop 10:00; @jain35 first half of the time, @internsafar2026 the rest | `Instagram_College_Comments` (`scheduled_instagram.sh 5 0 10:00`) | `instagram.college.daily0912` |
| 09:30 | Telegram bot chat: delete messages older than 24 h (bot + Sandeep + Windows PC; a bot can only delete < 48 h), hard stop 15 min, no Telegram unless FAILED | `Telegram_Bot_Cleanup` (`clear_old_messages.py`, `Launchers/scheduled_bot_cleanup.sh`) | `telegram.botcleanup.daily0930` |
| 10:30 | Inbox Hiring Emailer | `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` | `inbox.hiring.daily1630` (runs 10:30) |
| 10:45 | LinkedIn Easy Apply WAVE 2 of 3 (~20 min) | `LinkedIn_JobsAutomation` (`src/run_single_wave.sh 2`) | `linkedin.easyapply.wave2` |
| 11:00 | GitHub backup of the whole Seagate disk to csgorama-ai/test (only changes; keys / passwords left out; Telegram only on failure) | `Launchers/github_backup` | `github.backup.daily1100` |
| 12:00 | Designer comment: ONE comment on the newest post of @soul__n__souk (jain35) | `Instagram_Designer_Comments` | `instagram.designer.daily1200` |
| 12:16 (Mondays) | X @bangles65: InternSafar campaign (10 tweets), WEEKLY since 26 Dec (was twice a day) | `Twitter_Campaigns` (`scheduled_twitter.sh 12:16`) | `twitter.internsafar.daily1230` (runs Mon 12:16) |
| 13:50 | X @bangles65: MP replies, ONE reply - ALTERNATE days only (27, 29, 31 Dec ...); own window 13:50-14:10 | `Twitter_Campaigns` (`scheduled_mp_replies.sh 13:50 14:10`) | `twitter.mpreplies.daily1230` (runs 13:50) |
| 14:12 | X @bangles65 likes: 6 posts (user 30 Dec; was 3) from Sandeep's keyword list (`config/x_com_search_keywords.txt`, one keyword a day, Top tab) + ONE short DeepSeek reply under each of the first 3 liked posts (replies stay 3); own window 14:12-14:37, before WhatsApp 14:40 (was 23:10 until 28 Dec) | `Twitter_Campaigns` (`like_founders.py`, `scheduled_bangles_likes.sh 14:12 14:37`) | `twitter.bangleslikes.daily2310` (runs 14:12) |
| 15:22 | X engagement @AppKiAawaz: 3 cycles x (3 likes + 1 follow), hard stop 45 min (was 14:57 / 60 min until 25 Dec) | `Twitter_AppKiAawaz_Engage` | `twitter.appkiaawaz.engage.daily2215` (runs 15:22) |
| 16:55 | Instagram GPT Guru comments, extra daytime run (user 27 Dec): 5 per account, stop 17:42; @jain35 first half, @internsafar2026 the rest | `Instagram_College_Comments` (`scheduled_instagram.sh 5 0 17:42`) | `instagram.college.daily1655` |
| 18:30 | LinkedIn Easy Apply WAVE 3 of 3 (~20 min) | `LinkedIn_JobsAutomation` (`src/run_single_wave.sh 3`) | `linkedin.easyapply.wave3` |
| 19:02 | Daily comment: ONE comment on the newest post of @suneelcoach (Suneel Agarwal, communication coach; jain35; Kimi writes a reply to the post's idea), hard stop 7 min - moved 29 Dec from 22:02 (Campus now 22:00-23:00) | `Instagram_Designer_Comments` (`comment_designer.py --target suneelcoach`) | `instagram.suneelcoach.daily1050` (runs 19:02) |
| 19:10 | Instagram GPT Guru comments, early evening run: 5 per account, stop 20:00; @jain35 first half, @internsafar2026 the rest - moved 29 Dec from 22:10-23:40 (Campus now 22:00-23:00) | `Instagram_College_Comments` (`scheduled_instagram.sh 5 0 20:00`) | `instagram.college.daily2210` (runs 19:10) |
| 20:05 (Mon-Sat) | Instagram GPT Guru comments, evening run (user 27 Dec): 6 per account, stop 21:25; @jain35 first half, @internsafar2026 the rest | `Instagram_College_Comments` (`scheduled_instagram.sh 6 0 21:25`) | `instagram.college.daily2005` (Mon-Sat) |
| 20:05 (Sundays) | Weekly comments: one per account on the 12 accounts in `weekly_accounts.txt`, hard stop 80 min (was Sun 22:50 until 27 Dec) | `Instagram_Designer_Comments` (`comment_weekly.py`) | `instagram.weekly.sun1220` (runs Sun 20:05) |
| 20:30 | Email check + questions for Sandeep | `ATS/EmailActions`, `ATS/shared/ask_user.py` | `email.actions.twicedaily` |
| 21:05 | "Email reply needed" Telegram | `ATS/ResponseHandler/email_reply_needed.py` | `responses.emailreply.daily2105` |
| 21:30 | Instagram Suneel Agarwal campaign (communication skills; @jain35 only, ONE comment a day (was 8 until 27 Dec), with his LinkedIn / WhatsApp / Instagram @suneelcoach, stop 22:00; skips while a mobile-data run is on; Telegram lists the comment links) | `Instagram_College_Comments` (`IG_CAMPAIGN=suneel scheduled_instagram.sh 1 0 22:00`) | `instagram.suneel.daily2030` (runs 21:30) |
| 21:30 | Gmail clean-up: job mails that need nothing -> label `ApplicationReceived` + archived; AI decides per mail | `ATS/ResponseHandler/archive_confirmations.py` (`scheduled_archive_job_mails.sh`) | `gmail.archive.daily2130` |
| 19:00 | Telegram reminder: ACTION - turn the phone hotspot on and start the Campus Script (any time 19:00-22:00, the jobs after it wait 45 min; the script switches the Wi-Fi itself; not sent while a mobile-data run is going) - 21:55 on 29 Dec | `helper_scripts/campus_reminder_daily1900.command` | `campus.reminder.daily1900` (runs 19:00) |
| X special run (one-off, by the agent): @bangles65 likes ONE post per search keyword, likes only, ~2.5 min per keyword, 10-min break every 30 min, stops on any X warning (30 Dec: keywords 1-100) | `Twitter_Campaigns` (`Python_Scripts/x_investor_likes_special.py`, README `README_x_investor_likes_special.md`) | not scheduled |
| X investor finder (by the agent, in free windows): X People search for investor terms x places, DeepSeek sorts the bios -> `Database/x_investors.csv` | `Twitter_Campaigns` (`Python_Scripts/x_find_investors.py`, `README_x_find_investors.md`) | not scheduled |
| 23:42 | X @bangles65: MP replies, ONE reply - ALTERNATE days only; own window 23:42-00:05 (was 22:50 until 28 Dec, inside the 22:10 Instagram run) | `Twitter_Campaigns` (`scheduled_mp_replies.sh 23:42 00:05`) | `twitter.mpreplies.daily0600` (runs 23:42) |

WhatsApp has no conflict (user 2026-12-25): the 7 WhatsApp runs (08:30, 10:03, 11:35, 13:08, 14:40, 16:13, 17:45; each at
most 40 min) have their windows free of other browser jobs, with no exception since 26 Dec (Easy Apply wave 1 03:10,
Naukri jain35 00:15). In addition, no browser job starts while a WhatsApp message is being sent
(`Launchers/preflight.sh`, and the busy() lists of the Naukri / Instagram / Twitter wrappers).

Repeating jobs:

| When | Job | Project / script | launchd label |
|---|---|---|---|
| Every 2 h at :05 (00:05 ... 22:05) | WhatsApp new-message check | `WhatsApp_New_Message_Alerts` | `whatsapp.alerts.hourly` |
| Every 2 h at :10 (00:10 ... 22:10; summary at 20:10) | Job-application responses | `ATS/ResponseHandler` | `responses.every2h` |
| 08:30, 10:03, 11:35, 13:08, 14:40, 16:13, 17:45 | WhatsApp GPT Guru message to ONE college contact per run (text + portfolio link), daily cap 7 (user 2026-12-25; was 6 runs) | `WhatsApp_Posters` (`scheduled_whatsapp_posters.sh`) | `whatsapp.posters.6xdaily` |
| Every hour at :40 | Alert queue flush (retries undelivered Telegrams) | `shared/ntfy_gate.py` | `ntfy.queue.hourly` |
| Every hour at :00 | Status script | `/Volumes/Seagate/Launchers/half_hourly_status.py` | `status.halfhourly` |
| Always (on AC power) | Keep the Mac awake | - | `keepawake.onac` |

One-time jobs (remove themselves after running; delete the row once done). None at the moment
(last: 15 Dec 22:15 Instagram @jain35, 10 comments posted).

| When | Job | Script | launchd label |
|---|---|---|---|

Stopped (plist in `~/Library/LaunchAgents/_disabled/`): **Naukri jain35 / Gomathy / Milind** (`naukri.jain35.daily0830`, `naukri.gomathy.daily1030`, `naukri.milind.daily1530`, since 2026-12-27: moved to the Windows 10 laptop, zip `/Volumes/Seagate/Naukri_Win10_2026-12-27.zip`); LinkedIn Easy Apply wave 4 23:50 (`linkedin.easyapply.wave4`, since 2026-12-27: 3 waves a day are enough, user); Instagram 02:05 / 05:20 (`instagram.college.daily1405` / `.daily0520`, merged into the 00:50 and 03:55 runs on 2026-12-27); Instagram DMs 21:00 (`instagram.dm.daily2100`, since 2026-12-12); Campus hiring drive 16:35 (`campus.hiring.daily1635`, since 2026-12-24: on demand on mobile data, section 2a); InternSafar tweets 06:00 (`twitter.internsafar.daily0600`, since 26 Dec: the tweets are weekly, Mon 12:16); RCS campaigns (`rcs.bizathon.4xdaily`, `rcs.gptguru.phone2.3xdaily`, `rcs.cleanup.daily0630`); MSEDCL complaint tweets 22:15 (`twitter.msedcl.daily2215`, paused 21 Dec); **all ATS jobs** (Workday, ADP, Breezy, guest ATS, job portals, Naukri external links: the 10 `ats.*`, `jobportals.daily1230`, `naukri.external.daily0015` plists, since 2026-12-25: ATS now runs on the Windows 10 laptop, `/Volumes/Seagate/README_WINDOWS.md`; ADP follow-up and Breezy verify stopped with them); 
Run scripts, waits and logs per job: `/Volumes/Seagate/Launchers/README.md`.

## 5. Rules every project follows
- **Keys and passwords** (user 2026-12-20): never inside a script; keep them in a separate file that `/Volumes/Seagate/.gitignore` leaves out (`keysai/`, `nvidia_keys/`, `*credential*`, `.env`, `naukri_credentials.json` ...). The Seagate disk is backed up to a PUBLIC GitHub repo.
- **Human speed** on every website and online service: 60-150 s between applications/posts/messages, 6-15 s between
  page loads, 3-7 s per form step, typing key by key; at most 4 sign-ins per site per hour; on "too many attempts",
  HTTP 429 or a block page: stop that site for 45 minutes. Captchas are never solved.
- **Hard stop on every job** (user 2026-12-26): every scheduled job stops itself after a fixed time (`Launchers/hard_stop.sh` watchdog, started when the real work begins, or the job's own deadline). Only `keepawake.onac` runs without one (it is meant to run all the time). The Campus Script stops after 75 min.
- **X (x.com) in its own windows** (user 2026-12-28): no X job shares time with another browser job. Mon 12:16-13:06 InternSafar tweets; 13:50-14:10 MP replies; 14:12-14:37 @bangles65 likes; 15:22-16:07 @AppKiAawaz; 23:42-00:05 MP replies. MP replies / likes get a window end (2nd argument): a late start never runs past it.
- **Weekly jobs on different days** (user 2026-12-26): never two weekly jobs on the same weekday. Now: Monday = InternSafar tweets (12:16), Wednesday = cache + log cleanup (04:00), Sunday = weekly Instagram comments (20:05; the Mon-Sat 20:05 GPT Guru run does not run on Sundays, and on Sundays no GPT Guru run uses @jain35 - user 30 Dec). Free: Tue, Thu, Fri, Sat.
- **One automation at a time**: every scheduled script waits for the others (the rule is there to stop two jobs clashing on the
  same browser, profile or phone). Exception, user 2026-12-16, TRIAL: the two RCS phones run together, phone 2
  15 min after phone 1 - separate browsers (Chrome / Edge), profiles and phones; risk accepted because RCS is the
  longest process; while an Instagram event campaign runs,
  scheduled jobs are not run.
- **Alerts**: only when a job ends, through `shared/ntfy_gate.py`, to Telegram (@SandeepMacbot) only (ntfy stopped
  2026-12-13); one Telegram per message, nothing combined (2026-12-14); no "nothing to report" messages; serious errors only in the 09:00 failure report, as two messages: MAJOR (whole run failed) and Minor (single items) (2026-12-15).
- **Telegram content** (user 2026-12-16): ONLY (1) an action Sandeep has to take, and (2) the success / failure
  status of a run with its count (e.g. "@jain35: 10 comments - OK", "RCS Bizathon: 95 sent. OK."). No transactional
  detail: no recipients, handles, college names, tweet / comment text, post links or per-item lists. The 09:00
  failure report groups each cause once with a count, recipients removed (`redact()` in daily_failure_report.py).
  Exception (user 2026-12-26): the Instagram Suneel Agarwal campaign message lists the commented post links.
- **Alert wording** (user 2026-12-15): no short forms (Instagram not IG, Workday / company career sites not ATS,
  messages not DMs); every alert names the account it is about (e.g. @jain35, @internsafar2026, @AppKiAawaz);
  the failure report uses plain job names (`FRIENDLY` in `daily_failure_report.py`).
- **Questions only Sandeep can answer**: Telegram + email to jainsandeep729 (DeepSeek drafts, FOR YOU / FOR SCRIPT).
- **Code style**: follow the existing project patterns (`AGENTS.md`); back up a file as `<name>.bak_YYYYMMDD` before
  changing it; delete macOS `._*` files after writing on the Seagate (exFAT) disk.
- **Cache and temporary files** (user 2026-12-16): every project folder has `Cleanup_Cache_Temp.command`; the 04:00
  job (now weekly, Wednesday 04:00) cleans all folders on both disks. New project = copy that file into it. New browser profile = nothing to do
  (found automatically). Bot browser profiles live on the internal disk; their cache is emptied daily.
- **Documentation**: every project has a README; every run command is in `COMMANDS.md`; when a project is created or changed, its README and this file are
  updated in the same step. When a schedule is added, changed, stopped or removed, the table in section 4 is updated
  in the same step (user 2026-12-15).

## 6. Excluded / stopped (do not restart without asking Sandeep)
UKG, SAP SuccessFactors, Oracle Recruiting, Workable, Greenhouse, Lever, SmartRecruiters, iCIMS, Keka, Darwinbox, Ashby,
JazzHR; job portals Dice, JobStreet SG/MY, Reed, Totaljobs, CV-Library, StepStone DE, SEEK AU, Pracuj PL; Instagram DM
campaign (stopped 2026-12-12).
