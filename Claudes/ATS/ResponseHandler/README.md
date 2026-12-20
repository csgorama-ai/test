# ResponseHandler: replies to Sandeep's job applications

Reads new mail in `jainsandeep729@gmail.com` every 2 hours, sorts every job-application reply into one kind and
handles it with a script wherever it can. Sandeep is alerted only when he has to act himself.
User rule 2026-12-13: "handling the responses should be a project by itself ... wherever it can be handled by the script,
it should be handled by the script. It should not be done by the interactive AI."

Last updated: 2026-12-13.

## What it does with each kind of mail

| Kind | Example | What the script does | Sandeep |
|---|---|---|---|
| interview | "can we schedule a call", availability request | DeepSeek reply (3 time windows) saved as a **Gmail draft in the same thread** | IMMEDIATE Telegram + email to self |
| recruiter_question | CTC, notice period, work authorisation, "please reply Y/N" | DeepSeek reply from `answers.json` / `applicant.json` saved as a Gmail draft; unknowns marked `[PLEASE FILL: ...]` | Telegram + email to self: check the draft and send it |
| questionnaire | Breezy `/q/` forms, pre-interview questionnaires, assessments, Talent500 "Complete Application" | **eligibility check first** (below); nothing a script can fill | eligible / unclear: ONE combined "worth doing" Telegram per run (verdict, link, deadline); not eligible: ONE "not worth your time" Telegram |
| incomplete | ADP "Additional Information Needed" | left for `ADP/03_Followup_Incomplete` (17:35), which reads each ADP job page, checks eligibility and only retries eligible jobs | not eligible: one Telegram from the follow-up (each job once) |
| incomplete (not ADP) | Mastercard / Conduent / NOVENCO "complete your application" | eligibility check first | as for questionnaires |
| verification | Breezy "Complete your application" (verify email), codes | left for `BreezyHR/03_Verify_Applications` / ADP scripts | - |
| confirmation | "thank you for applying" | tracker: CONFIRMED | 20:10 daily summary |
| rejection | "moved forward with other candidates" | tracker: REJECTED | 20:10 daily summary |
| profile | Bayt / NaukriGulf / Hiredly "Employers want to see your education", "complete your profile" | the portal profile is fixed once (e.g. `JobPortals/bayt_profile.py --cv-education`) | one line in the combined alert, at most once a week per portal |
| other | job alerts, newsletters, candidate-experience surveys | ignored | - |

**Draft-first (2026-12-13):** the script never sends a reply to an employer. Drafts are saved with IMAP APPEND to
`[Gmail]/Drafts` with `In-Reply-To` / `References`, so they show in the same Gmail thread, ready to send with one click.

## How it sorts
1. Quick rules (`RULE_KINDS` regexes, no AI call), applied after `strip_css()` removes inline CSS from HTML mails:
   survey (subject only) -> other; verification; incomplete; questionnaire; rejection; confirmation.
   - A "thank you" that also asks for a call / questions / a form goes to DeepSeek instead.
   - `no-reply@*.breezy-mail.com` "Complete your application" = verification; Talent500 "Complete Application" = questionnaire.
2. Senders in `NOISE_FROM` (LinkedIn, Naukri, Indeed, newsletters...) or mails without a job word -> other.
3. The rest: DeepSeek (`KIND_PROMPT`, JSON: kind, company, job title, deadline, questions, link).
4. Company name (`company_of`): sender name unless it is an ATS (Workday, ADP, Breezy...), else from the subject
   ("ZEISS |", "in KONE", "Your Sanofi Application", "Re: Simera Sense opportunity"), else the Workday / Breezy tenant;
   blank rather than "Myworkday" / "Adp".

## Eligibility check (2026-12-13)
User rule: before Sandeep (or a script) spends time on "more information needed" / "complete your application" /
questionnaire, check that the job is open to him. Most jobs abroad were applied to on a 1% chance.
`ATS/shared/eligibility.py`:
1. `find_job()`: the job, from our own records in every `ATS/*/data/apply_results.jsonl` / `pulled_jobs.jsonl`
   (company from the Breezy / Workday sender or the company name, then the best title match). No network.
2. The job page: one plain HTTP read for the handler (`http_text`, Breezy / Phenom / Teamtailor pages are
   server-rendered); a Chrome page read for ADP inside the ADP follow-up (`check_urls`). Human pause before each read.
3. `assess()`: rule hits (citizenship, security clearance, no sponsorship, "must be authorised to work in <country>")
   + DeepSeek: verdict `eligible` / `not_eligible` / `unclear`, relevance, work mode, restrictions, reason.
   India / Gulf / remote open to India = fine; on-site or hybrid elsewhere without sponsorship = not eligible;
   clinical, dietary, trades, site construction, facilities = not relevant.
4. Cached in `ATS/data/eligibility.json`: each job page is read once; each "not eligible" Telegram is sent once.

## Daily "Email reply needed" Telegram (2026-12-14)
User rule: one Telegram focused only on job emails that need an answer by REPLYING TO THE EMAIL (not a portal / form).
`email_reply_needed.py`, daily at 21:05 (after the 20:10 handler run):
- Candidates from the tracker (last 3 days): interview / recruiter_question always; questionnaire / incomplete / "Re:"
  confirmations only from a person or reply relay (Breezy `candidate-...@x.breezy-mail.com`), never ATS system addresses
  (`jobs@adp.com`, "Do Not Reply", Workday notifications). Plain "thank you for applying" mails are skipped.
- One read-only IMAP login, 6-10 s between reads. Reads Reply-To (e.g. GE Vernova mails come from `@myworkday.com` but
  Reply-To is the recruiter), skips threads he already replied to, then DeepSeek / NVIDIA decides "email reply needed?".
- ONE Telegram "Email reply needed (N)": company, job, reply address, what they ask, deadline, Gmail link, whether a
  draft exists. Nothing sent when there are none. Each mail checked once (table `reply_check`); a failed Telegram is
  retried next run.
- First run 2026-12-14 (7 days, 23 candidates): 2 need a reply: GE Vernova (Y/N work authorisation + sponsorship,
  deadline 16 Dec) and YMCA of Central Texas (interview availability).

## Files
| Path | What |
|---|---|
| `handle_responses.py` | the handler |
| `email_reply_needed.py` | daily "Email reply needed" Telegram (see above); table `reply_check` in `responses.db` |
| `/Volumes/Seagate/Launchers/scheduled_email_reply_needed.sh` | its scheduled run (waits for other Gmail users up to 60 min), log `Launchers/logs/scheduled_email_reply_needed.log` |
| `~/Downloads/Claudes/helper_scripts/email_reply_needed_daily.command`, `~/Library/LaunchAgents/com.sandeep.responses.emailreply.daily2105.plist` | launchd daily 21:05 via Terminal |
| `data/responses.db` | tracker: table `mail` (one row per handled mail: kind, company, action, draft text) and `applications` (company, job title, latest status) |
| `logs/responses_YYYYMM.log` | one line per handled mail |
| `/Volumes/Seagate/Launchers/scheduled_responses.sh` | scheduled run: waits for other Gmail users (ADP, Breezy verifier, email check, Inbox Hiring Emailer) up to 60 min, else skips quietly; `--summary` at the 20:10 run |
| `~/Downloads/Claudes/helper_scripts/responses_scheduled_every2h.command` | opened by launchd in Terminal; closes its own window |
| `~/Library/LaunchAgents/com.sandeep.responses.every2h.plist` | schedule: 00:10, 02:10 ... 22:10 |

Uses `ATS/shared/otp.py` (Gmail credentials, body text), `ATS/shared/llm_answer.py` (DeepSeek),
`/Volumes/Seagate/Claudes/shared/ntfy_gate.py` (Telegram), `ATS/config/applicant.json` + `answers.json` (facts for drafts).

## Usage
```
cd /Volumes/Seagate/Claudes/ATS/ResponseHandler
python3 handle_responses.py --hours 72 --dry-run     # classify and print only: no drafts, alerts or DB writes
python3 handle_responses.py --hours 26               # normal run (what the schedule does)
python3 handle_responses.py --hours 26 --summary     # plus the 24-hour summary to Telegram + email
python3 handle_responses.py --hours 72 --quiet       # mail older than 26 h only recorded (first run, no flood)
python3 email_reply_needed.py --days 3               # email-reply-needed Telegram (what the 21:05 schedule does)
python3 email_reply_needed.py --days 7 --dry-run     # check and print only: no Telegram, no DB writes
```
Mail already in `responses.db` is never handled twice. One IMAP login per run; on a dropped connection it waits 30 s
and reconnects once, otherwise it stops and the next run carries on.

## History
- 2026-12-13: built; 72-hour dry run (378 mails) -> fixed Breezy verification read as incomplete (CSS), company names
  ("Myworkday", "Adp", " body"), survey read as questionnaire, Breezy form links read as confirmation, more rejection
  wordings, alerts batched into one per run, IMAP reconnect. First live run with `--quiet` (241 backlog mails recorded,
  one combined alert with 4 items, 21 ADP mails left for the follow-up). Scheduled every 2 hours.

- 2026-12-13 20:40: eligibility check before any incomplete / questionnaire request (handler + ADP follow-up);
  one-off backlog pass `Launchers/oneoff_eligibility_backlog.sh` (log `Launchers/logs/oneoff_eligibility_backlog.log`).

## Open
- Breezy `/q/` questionnaires: not to be automated (user 2026-12-14). Each employer has its own form, and questions
  should have been asked on the job portal itself; eligible ones are only reported.
- ADP "profile incomplete" mails that say "select Tasks": the ADP follow-up does not open Tasks yet.
- Email replies: to be discussed (user 2026-12-14). Portal questions cannot be answered by email; only mails with a
  real reply address (recruiter Reply-To, Breezy relay) need one, and those are listed by `email_reply_needed.py`.
  Up to 2026-12-14 no Gmail draft had been saved (the two such mails came in before the handler went live).

## Daily Gmail clean-up: archive job mails that need nothing (2026-12-16/17)
`archive_confirmations.py`, daily 21:30 (`/Volumes/Seagate/Launchers/scheduled_archive_job_mails.sh`, launchd
`com.sandeep.gmail.archive.daily2130`), after the 21:05 reply check.
- Candidates: tracker kinds `confirmation` + `rejection` (last 3 days). Never: mails the reply check flagged
  (reply_check needed = 1), a person's "Re:" thread the reply check has not seen, mails already out of the Inbox.
- AI per mail, not keywords (user): received / rejected / other + action_needed. Only received / rejected with no
  action -> label `ApplicationReceived` + removed from the Inbox (nothing deleted). Digests, reminders, "keep track
  of your status" mails with a step to do stay in the Inbox. Verdict stored in table `archived_confirmations`.
- AI order (user): 3 random NVIDIA keys (6-10 s apart), then DeepSeek. NVIDIA skipped for the rest of a run after
  every key failed on 3 mails in a row (all keys failing since 15 Dec).
- One IMAP login, batches of 20, 6-10 s between Gmail requests. Telegram: "Gmail: N job mails archived (X received,
  Y rejections)" only when something was archived.
- 17 Dec: dry run 119 mails (100 would archive, 19 kept, all cautious); backlog run 30 days: 413 checked, 381 archived
  (190 received, 191 rejections), 32 kept.
