# Claudes: central directory (start here)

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
| Apply to LinkedIn Easy Apply jobs | `LinkedIn_JobsAutomation` | scheduled 07:00 |
| Apply on Naukri (Sandeep / Gomathy / Milind) | `Naukri_Automation_37`, `Chrome Gomathy_72`, `Milind_62` | scheduled 08:30 daily; Gomathy / Milind alternate at 15:30 |
| Apply on company career sites (ATS) | `ATS/` (see `ATS/ATS_RESEARCH_README.md`) | Workday, ADP, Breezy, Phenom, Teamtailor, Manatal, Zoho: scheduled |
| Apply on job portals (NaukriGulf, Hiredly, Bayt) | `ATS/JobPortals` | scheduled 12:30 |
| Apply to Naukri jobs that link to a company site | `ATS/JobPortals` (`naukri_external_links.py`) | scheduled 00:15 |
| Email recruiters who post "hiring" on LinkedIn | `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` (+ `_archived_hiring_emailers`) | scheduled 21:15 |
| See which emails need my reply | `ATS/EmailActions` | scheduled 08:00 / 20:30 |
| Handle replies to my job applications (interview / recruiter drafts in Gmail, questionnaires, rejections) | `ATS/ResponseHandler` (README there) | every 2 hours at :10, summary 20:10 |
| Get questions only I can answer (Telegram + email) | `ATS/shared/ask_user.py` | runs after the email check |
| Comment on college Instagram posts (competition campaign) | `Instagram_College_Comments` | scheduled 05:20 + 22:30 |
| Run an Instagram event campaign for one city | `Instagram_College_Comments` -> `launchers/Run_Event_Campaign.command` | on request only (ask the agent) |
| Delete one of our Instagram comments | `Instagram_College_Comments/src/delete_my_comment.py` | by hand |
| Post certificates (one image per post) on Instagram @internsafar2026 | `Instagram_Certificates`: put images in `input/`, double-click `Post_Certificates.command` (README there) | on demand only |
| Make posters / certificates / decks / documents with Kimi (NVIDIA) or DeepSeek; CadraThon poster designs | `KimiStudio` (README_MAC.md there; `source .venv/bin/activate` first) | by hand |
| Like / comment on Instagram (jain35) | `Instagram_Automation`, `Excis` | by hand (launchers) |
| Tweet college campaigns (InternSafar) | `Twitter_Campaigns` | scheduled 06:00 / 12:30 |
| Email employers / colleges (InternSafari, GCC) | `~/Downloads/Claudes/elasticmail` (see its `README_FOLDERS.txt`) | by hand, batch launchers |
| Partnership / investor outreach pipeline | `~/Downloads/Claudes/investment` (README there) | by hand |
| Find investors for my startup (VCs, angels, seed funds, accelerators, 46 countries) | `~/Downloads/Claudes/elasticmail/investor_scrape` (README there); list: `investors_outreach.csv` | by hand, long run |
| Send RCS messages (Google Messages) to India colleges, e.g. Bizathon | `Mumbai_Colleges_RCS` (README there) | 08:00 / 13:00 / 18:00, 100 per run |
| Delete "<name> joined Telegram" chats | `Telegram_Joined_Cleanup` (README there) | daily 22:00, 10 min |
| Get WhatsApp "new message" alerts | `Mumbai_Colleges_RCS` | PlacementHub RCS campaigns to college TPO phones via Google Messages for Web (7249072620); text, then poster | live: 3 runs a day x 100 (since 2026-12-14) | yes |
| `Telegram_Joined_Cleanup` | Deletes chats that only say "<name> joined Telegram" (Telegram Web, own Firefox 2834) | live: daily 22:00 (since 2026-12-14) | yes |
| `WhatsApp_New_Message_Alerts` | every 2 hours |
| Get alerts (Telegram only; ntfy stopped 2026-12-13) | `shared/ntfy_gate.py` | used by every script |
| See what failed in scheduled runs | `/Volumes/Seagate/Launchers/daily_failure_report.py` | 09:00 daily |
| Back up the whole Seagate disk to GitHub (csgorama-ai/test, public; no keys / passwords) | `/Volumes/Seagate/Launchers/github_backup` (README there); by hand: `Backup_Seagate_to_GitHub.command` | daily 11:00 |
| Find lawyers' contact details (Pune etc.) | `Lawyer_Contacts_India` | by hand (parked) |

## 2a. On demand on MOBILE DATA (Google searches for LinkedIn posts) - ask the agent by these names
Rule (user 2026-12-24): Google blocks the home Wi-Fi IP, so the projects that search Google for LinkedIn posts run ONLY
on demand, after Sandeep switches the computer to MOBILE DATA (phone hotspot; its IP changes often, fewer blocks).
Never scheduled. Best time 19:00-24:00 - this window is kept free of other heavy jobs. Everything else stays on the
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
| `Naukri_Automation_37` | Naukri auto-apply for Sandeep (jain35), Firefox 2828, AI chatbot answers | live, 08:30 | yes |
| `Chrome Gomathy_72` | Naukri auto-apply for Gomathy, Firefox 2829 (Chrome fallback) | live, 10:30 | yes |
| `Chrome Amatullah_73` | Naukri auto-apply for Amatullah | not scheduled on the Mac | yes |
| `Milind_62` | Naukri auto-apply for Milind Bhore (HR leadership), Firefox 2832; report email to Milind | live, 15:30 (ported 2026-12-12) | yes (Windows text, to update) |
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
| `JobPortals` | NaukriGulf, Hiredly, Bayt apply; Naukri external links; Europe board link collector + router | live: 12:30 and 00:15 |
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
| `Instagram_College_Comments` | PlacementHub competition comments on college posts (jain35 Firefox + internsafar2026 Brave); event campaigns per city; DM campaign stopped 2026-12-12 | comments 05:20; events on request | to write |
| `Instagram_Certificates` | Posts competition certificates from `input/` on @internsafar2026 (Brave 9227), fresh browser per post, max 10 per run; posted -> `processed/`, unclear -> `needs_check/`; captions set per event in the script | on demand (since 2026-12-20) | yes |
| `KimiStudio` | Kimi / DeepSeek design studio from the Windows PC: posters, certificates, standees, decks, documents; `retry_kimi.py` keeps asking Kimi for the CadraThon poster designs. Keys in `keys/`, fonts in `shared/fonts/` - both kept out of GitHub | set up 21 Dec 2026; by hand | `README_MAC.md` |
| `Campus_Hiring_Drive_LinkedIn` | 8 Google searches for LinkedIn "campus hiring drive" posts -> opens the posts -> college / TPO contacts CSV -> CSV on Telegram (Edge, own profile, port 9333) | ON DEMAND only, on mobile data ("Campus Script", section 2a; daily 16:35 schedule removed 24 Dec 2026) | `README_MAC.md` |
| `Instagram_Automation` | Like and comment on Instagram from jain35 (Firefox 2831) | by hand | yes |
| `Excis` | Instagram comments from jain35 for Excis (Firefox 2831) | by hand | yes |
| `Twitter_Campaigns` | InternSafar tweets to college / state handles (Firefox); daily complaints from @AppKiAawaz (Brave, since 2026-12-16): MSEDCL power rates, PMC Hadapsar station roads | 06:00, 12:30; 22:15 | `README_MAC.md` |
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
launchd: 2026-12-15 16:05 (29 loaded jobs); since then added: MSEDCL tweet 22:15, cache cleanup 04:00, Instagram evening 22:30, RCS phone 2 08:15 / 13:15 / 18:15, Gmail archive 21:30.

Evening window (user 2026-12-24): 19:00-24:00 is kept for the on-demand Google-search projects on mobile data
(section 2a). Heavy jobs were moved out of it; the small checks still scheduled there (email check 20:30, reply needed
21:05, Gmail archive 21:30, responses / WhatsApp check every 2 h, hourly status / Telegram retry) and every other job
SKIP their run while `/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag` is set by a running on-demand launcher.

| Time (IST) | Job | Project / script | launchd label (`com.sandeep.` + ...) |
|---|---|---|---|
| 00:15 | Naukri jobs that link to company sites | `ATS/JobPortals` (`naukri_external_links.py`) | `naukri.external.daily0015` |
| 00:50 | Instagram college comments, night run: 6 per account, stop 01:55 (was 22:30 until 24 Dec) | `Instagram_College_Comments` (`scheduled_instagram.sh 6 0 01:55`) | `instagram.college.daily2230` (runs 00:50) |
| 01:00 | Guest ATS pull (Teamtailor, Zoho, Manatal, Phenom) | `ATS/shared/pull_guest_jobs.py` | `ats.guest.pull.daily0100` |
| 02:00 | ADP job pull | `ATS/ADP/01_Pull_Jobs` | `ats.adp.pull.daily0200` |
| 03:00 | Breezy job pull | `ATS/BreezyHR/01_Pull_Jobs` | `ats.breezy.pull.daily0300` |
| 04:00 | Cache / temporary-file cleanup, every project folder on BOTH disks (browser caches, `__pycache__`, `._*`, old `*.tmp`; never logins, databases, logs, code) | `/Volumes/Seagate/Launchers/cleanup_caches.py` (each folder: `Cleanup_Cache_Temp.command`) | `cleanup.caches.daily0400` |
| 04:30 | Workday job pull | `ATS` (`scheduled_ats_pull.sh`) | `ats.pull.daily0430` |
| 05:20 | Instagram college comments (jain35 Firefox, then internsafar2026 Brave, 10 each) | `Instagram_College_Comments` | `instagram.college.daily0520` |
| 06:00 | Twitter InternSafar campaign (10 tweets) | `Twitter_Campaigns` | `twitter.internsafar.daily0600` |
| 06:30 | RCS cleanup (only after a campaign day) | `Mumbai_Colleges_RCS` | `rcs.cleanup.daily0630` |
| 07:00 | LinkedIn Easy Apply | `LinkedIn_JobsAutomation` | `linkedin.easyapply.daily0700` |
| 07:30 | Telegram joined-chat cleanup (10 min; was 22:00 until 24 Dec) | `Telegram_Joined_Cleanup` | `telegram.cleanup.daily2200` (runs 07:30) |
| 08:00 | Email check + questions for Sandeep | `ATS/EmailActions`, `ATS/shared/ask_user.py` | `email.actions.twicedaily` |
| 08:00 | RCS Bizathon campaign (1 of 3) | `Mumbai_Colleges_RCS` | `rcs.bizathon.4xdaily` |
| 08:15 | RCS GPT GURU text + image campaign from phone 8275472153 (Edge), 1 of 3, up to 100, hard stop 195 min - TRIAL, runs together with phone 1 (15 min later) | `Mumbai_Colleges_RCS` (`scheduled_rcs_phone2.sh`) | `rcs.gptguru.phone2.3xdaily` |
| 08:30 | Naukri apply, Sandeep (jain35), hard stop 75 min | `Naukri_Automation_37` | `naukri.jain35.daily0830` |
| 09:00 | Failure report: MAJOR + Minor Telegrams | `/Volumes/Seagate/Launchers/daily_failure_report.py` | `failure.report.daily0900` |
| 10:30 | Inbox Hiring Emailer (was 21:15 until 24 Dec) | `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` | `inbox.hiring.daily1630` (runs 10:30) |
| 11:00 | GitHub backup of the whole Seagate disk to csgorama-ai/test (only changes; keys / passwords left out; Telegram only on failure) | `Launchers/github_backup` | `github.backup.daily1100` |
| 11:00 | X engagement @AppKiAawaz: 3 cycles x (3 likes + 1 follow), hard stop 60 min (was 22:15 until 24 Dec) | `Twitter_AppKiAawaz_Engage` | `twitter.appkiaawaz.engage.daily2215` (runs 11:00) |
| 12:30 | Job portals (NaukriGulf, Bayt, Hiredly; 30 min) | `ATS/JobPortals` | `jobportals.daily1230` |
| 12:30 | Twitter InternSafar campaign (10 tweets) | `Twitter_Campaigns` | `twitter.internsafar.daily1230` |
| 13:00 | RCS Bizathon campaign (2 of 3) | `Mumbai_Colleges_RCS` | `rcs.bizathon.4xdaily` |
| 13:15 | RCS GPT GURU text + image campaign from phone 8275472153 (Edge), 2 of 3, up to 100, hard stop 195 min - TRIAL, runs together with phone 1 (15 min later) | `Mumbai_Colleges_RCS` (`scheduled_rcs_phone2.sh`) | `rcs.gptguru.phone2.3xdaily` |
| 13:30 | Workday apply | `ATS/Workday` | `ats.workday.daily1330` |
| 15:30 | Naukri apply, Gomathy OR Milind - they ALTERNATE (Gomathy 17, 19, 21 Dec ...; Milind 18, 20, 22 Dec ...); never both on one day; hard stop 60 min for both | `Chrome Gomathy_72`, `Milind_62` | `naukri.gomathy.daily1030` (runs 15:30), `naukri.milind.daily1530` |
| 16:35 | Instagram college comments (GPT Guru, 2 comments per college), 7 per account, stop 17:30 (was 19:15 until 24 Dec) | `Instagram_College_Comments` (`scheduled_instagram.sh 7 0 17:30`) | `instagram.college.daily1915` (runs 16:35) |
| 17:35 | ADP follow-up of incomplete applications, then ADP apply (80 min) | `ATS/ADP` | `ats.adp.apply.daily1735` |
| 18:00 | Breezy apply | `ATS/BreezyHR` | `ats.breezy.apply.daily1800` |
| 18:00 | RCS Bizathon campaign (3 of 3) | `Mumbai_Colleges_RCS` | `rcs.bizathon.4xdaily` |
| 18:15 | RCS GPT GURU text + image campaign from phone 8275472153 (Edge), 3 of 3, up to 100, hard stop 195 min - TRIAL, runs together with phone 1 (15 min later) | `Mumbai_Colleges_RCS` (`scheduled_rcs_phone2.sh`) | `rcs.gptguru.phone2.3xdaily` |
| 19:45 | Guest ATS apply (Phenom, Teamtailor, Manatal, Zoho) | `ATS` (`scheduled_guest_ats.sh`) | `ats.guest.apply.daily1945` |
| 20:30 | Email check + questions for Sandeep | `ATS/EmailActions`, `ATS/shared/ask_user.py` | `email.actions.twicedaily` |
| 21:05 | "Email reply needed" Telegram | `ATS/ResponseHandler/email_reply_needed.py` | `responses.emailreply.daily2105` |
| 21:30 | Gmail clean-up: job mails that need nothing ("application received", "not considering you") -> label `ApplicationReceived` + archived; AI decides per mail (3 random NVIDIA keys, then DeepSeek) | `ATS/ResponseHandler/archive_confirmations.py` (`scheduled_archive_job_mails.sh`) | `gmail.archive.daily2130` |
| 22:15 (PAUSED 21 Dec: engagement first, Sandeep decides) | ALL complaint tweets from @AppKiAawaz (Brave), one after the other, 60-150 s apart, new wording daily: MSEDCL power rates, PMC Hadapsar station roads (@PMCPune @CPPuneCity), MyGate feature request (@MyGate_com); new complaints are added to this same run (`TOPICS`); first run 16 Dec 2026 | `Twitter_Campaigns/Python_Scripts/post_msedcl_complaint.py` | `twitter.msedcl.daily2215` |

Repeating jobs:

| When | Job | Project / script | launchd label |
|---|---|---|---|
| Every 2 h at :05 (00:05 ... 22:05) | WhatsApp new-message check | `WhatsApp_New_Message_Alerts` | `whatsapp.alerts.hourly` |
| Every 2 h at :10 (00:10 ... 22:10; summary at 20:10) | Job-application responses | `ATS/ResponseHandler` | `responses.every2h` |
| 09:00, 10:45, 12:30, 14:15, 16:00, 17:45 | WhatsApp GPT Guru message to ONE college contact per run (text + portfolio link), daily cap 6 (user 2026-12-24) | `WhatsApp_Posters` (`scheduled_whatsapp_posters.sh`) | `whatsapp.posters.6xdaily` |
| Every hour at :40 | Alert queue flush (retries undelivered Telegrams) | `shared/ntfy_gate.py` | `ntfy.queue.hourly` |
| Every hour at :00 | Status script | `/Volumes/Seagate/Launchers/half_hourly_status.py` | `status.halfhourly` |
| Always (on AC power) | Keep the Mac awake | - | `keepawake.onac` |

One-time jobs (remove themselves after running; delete the row once done). None at the moment
(last: 15 Dec 22:15 Instagram @jain35, 10 comments posted).

| When | Job | Script | launchd label |
|---|---|---|---|

Stopped (plist in `~/Library/LaunchAgents/_disabled/`): Instagram DMs 21:00 (`instagram.dm.daily2100`, since 2026-12-12); Campus hiring drive 16:35 (`campus.hiring.daily1635`, since 2026-12-24: on demand on mobile data, section 2a).
Run scripts, waits and logs per job: `/Volumes/Seagate/Launchers/README.md`.

## 5. Rules every project follows
- **Keys and passwords** (user 2026-12-20): never inside a script; keep them in a separate file that `/Volumes/Seagate/.gitignore` leaves out (`keysai/`, `nvidia_keys/`, `*credential*`, `.env`, `naukri_credentials.json` ...). The Seagate disk is backed up to a PUBLIC GitHub repo.
- **Human speed** on every website and online service: 60-150 s between applications/posts/messages, 6-15 s between
  page loads, 3-7 s per form step, typing key by key; at most 4 sign-ins per site per hour; on "too many attempts",
  HTTP 429 or a block page: stop that site for 45 minutes. Captchas are never solved.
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
- **Alert wording** (user 2026-12-15): no short forms (Instagram not IG, Workday / company career sites not ATS,
  messages not DMs); every alert names the account it is about (e.g. @jain35, @internsafar2026, @AppKiAawaz);
  the failure report uses plain job names (`FRIENDLY` in `daily_failure_report.py`).
- **Questions only Sandeep can answer**: Telegram + email to jainsandeep729 (DeepSeek drafts, FOR YOU / FOR SCRIPT).
- **Code style**: follow the existing project patterns (`AGENTS.md`); back up a file as `<name>.bak_YYYYMMDD` before
  changing it; delete macOS `._*` files after writing on the Seagate (exFAT) disk.
- **Cache and temporary files** (user 2026-12-16): every project folder has `Cleanup_Cache_Temp.command`; the 04:00
  job cleans all folders on both disks. New project = copy that file into it. New browser profile = nothing to do
  (found automatically). Bot browser profiles live on the internal disk; their cache is emptied daily.
- **Documentation**: every project has a README; when a project is created or changed, its README and this file are
  updated in the same step. When a schedule is added, changed, stopped or removed, the table in section 4 is updated
  in the same step (user 2026-12-15).

## 6. Excluded / stopped (do not restart without asking Sandeep)
UKG, SAP SuccessFactors, Oracle Recruiting, Workable, Greenhouse, Lever, SmartRecruiters, iCIMS, Keka, Darwinbox, Ashby,
JazzHR; job portals Dice, JobStreet SG/MY, Reed, Totaljobs, CV-Library, StepStone DE, SEEK AU, Pracuj PL; Instagram DM
campaign (stopped 2026-12-12).
