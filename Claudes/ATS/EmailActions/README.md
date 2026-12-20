# EmailActions: human emails that need a reply
Reads `jainsandeep729@gmail.com` twice a day (read-only) and picks out the emails written by a person that need something
from Sandeep: a recruiter, hiring manager, HR, a college or TPO contact, a partner. Automated mail never counts, even when
it asks him to act (ATS notices, job alerts, newsletters, bounces, his own automation reports). Those are handled by
`ResponseHandler` and the ATS projects. After each check, `ATS/shared/ask_user.py` sends the questions only Sandeep can answer.
Last updated: 2026-12-14.
## What it does
| Step | What |
|---|---|
| 1. Search | Gmail search (`X-GM-RAW`) for mail of the last 2 days (first run: 7 days), without sent mail, promotions, social, forums, verification codes and OTP mails. |
| 2. Filter | `automated()` drops no-reply / notification / mailer-daemon senders. Mail "via LinkedIn" from a person is kept. Threads Sandeep already replied to are dropped. |
| 3. AI check | `llm_chat` (DeepSeek, through `ATS/shared/llm_answer.py`) screens the subjects, then reads up to 150 mails in full and says which need an action, with a one-line action and a Gmail link. If every AI provider fails, a keyword fallback (`FALLBACK_RE`) still reports interview / assessment / "please reply" mails. |
| 4. Report | A report file in `logs/`, an email to himself and an alert (through the Telegram gate). Each item is marked `NEW` the first time. |
| 5. Questions | The scheduled script then runs `ATS/shared/ask_user.py --scan-results --scan-email --hours 24`: one Telegram and one email with draft answers marked FOR YOU / FOR SCRIPT. |
Nothing in the mailbox is changed: the folder is opened read-only and bodies are read with `BODY.PEEK`.
One Gmail login per run; 6-15 s between IMAP reads and AI calls (human speed).
## Files
| Path | What |
|---|---|
| `check_email_actions.py` | the check (`check_email_actions.py.bak_20261210` = backup) |
| `data/classified.json` | Message-ID to AI verdict, so each mail is judged once (about 1,458 entries; `VERDICT_VERSION = 2`: older verdicts are re-checked) |
| `data/state.json` | `first_run_done` and `last_run` times |
| `logs/email_actions_<date>_<time>.txt` | one report per run: each item with date, sender, subject, the action and a Gmail link |
| `/Volumes/Seagate/Launchers/scheduled_email_actions.sh` | scheduled run: waits up to 90 min for the runs that use Gmail (Workday, ADP, Breezy, guest-form ATS, another check, Inbox Hiring Emailer), then runs the check and `ask_user.py` |
| `~/Downloads/Claudes/helper_scripts/email_actions_scheduled_twicedaily.command` | opened by launchd in Terminal; closes its own window |
| `~/Library/LaunchAgents/com.sandeep.email.actions.twicedaily.plist` | schedule: 08:00 and 20:30 |
Uses `ATS/shared/otp.py` (Gmail login and body text), `ATS/shared/human.py` (pacing, blocks), `ATS/shared/llm_answer.py` (DeepSeek),
`ATS/shared/common.py` (`notify`, `email_self`), the app-password file `ATS/email_config729.json`.
## Usage
```
cd /Volumes/Seagate/Claudes/ATS/EmailActions
python3 check_email_actions.py --dry-run      # print only: no alert, no email, state kept
python3 check_email_actions.py                # normal run (what the schedule does)
python3 check_email_actions.py --days 5       # override the window (default 7 on the first run, then 2)
```
A normal run logs in to Gmail once and sends an alert and an email to himself.
## Schedule
08:00 and 20:30 daily. The log is `Launchers/logs/scheduled_email_actions.log`; the latest runs finished with exit 0
(2026-12-13 08:01 and 21:46; the evening run waited 75 min for other jobs).
## History
- 2026-12-10: built; first run looked at 7 days. Same day: rule changed to human-written mail only (`HUMAN_RULE`, `VERDICT_VERSION = 2`), automated mail dropped.
- 2026-12-12: `ask_user.py` added after each check (questions only Sandeep can answer); the scheduled script waits for other Gmail users before it starts.
- 2026-12-13: alerts now go to Telegram only (ntfy stopped); `ResponseHandler` (every 2 hours) took over job-application replies.
## Open
- The report still lists a few mails that are not job related (a student internship request, career-coaching offers). The human-only rule keeps them.
- The AI verdicts are cached forever per mail; a mail that gets a later follow-up is judged again only if its Message-ID is new.
