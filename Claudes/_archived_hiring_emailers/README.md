# _archived_hiring_emailers: older LinkedIn Hiring Post Emailer versions (archived)

## What it does
Holds two older copies of the "LinkedIn Hiring Post Emailer": it finds LinkedIn posts where recruiters say they are hiring, drafts a tailored CV and email with AI, and sends it by Gmail SMTP. It is kept for reference and because the `Zhiring_*` modules are still named in the top-level Claudes README as support code. The live successor is `/Volumes/Seagate/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68`.

## Status
Archived. No LaunchAgent, `/Volumes/Seagate/Launchers/*.sh` or helper script references this folder. The newest logs are dated 24 Dec 2026, so something may still write there; this is unclear.

## Main files
| Path | What it is |
|---|---|
| `LinkedIn_Hiring_Post_Emailer/` | Primary-account version (Firefox, Windows .bat launchers) |
| `LinkedIn_Hiring_Post_Emailer/src/Zhiring_suite.py`, `Zhiring_search_suite.py`, `Zhiring_tasks.py` | Main suite, search and task code |
| `LinkedIn_Hiring_Post_Emailer/src/Zhiring_cv_tailor.py`, `Zhiring_prompts.py`, `Zhiring_db.py`, `Zhiring_utils.py`, `Zhiring_config.py` | CV tailoring, AI prompts, SQLite access, helpers, config loader |
| `LinkedIn_Hiring_Post_Emailer/bin/*.bat` | Windows launchers (`hiring_search_suite.bat`, `LinkedIn_HiringPostEmailer_PrimaryAccount_Firefox_42.bat`) |
| `LinkedIn_Hiring_Post_Emailer/config/*.json` | Settings, search terms and sources. `hiring_email_settings.json` holds the email login, not shown |
| `LinkedIn_Hiring_Post_Emailer/data/hiring_post_emails.db` | SQLite DB of posts and sent emails |
| `LinkedIn_Hiring_Post_Emailer/logs_and_reports/` | Run logs, 11 to 24 Dec 2026 |
| `LinkedIn_Hiring_Post_Emailer/AGENTS.md` | Rules for coding agents (validate after every change) |
| `LinkedIn_Hiring_Post_Emailer_Sandeep/` | Copy for the second LinkedIn account, using Chrome Profile 2 and a send-and-rest loop. Has its own README.md, config, DB, `src/` (plus `chrome_utils.py`) and one .bat |
| `Cleanup_Cache_Temp.command` | Cache cleanup (see `/Volumes/Seagate/Launchers/cleanup_caches.py`) |

## How to run
Not meant to be run. The launchers are Windows .bat files with `E:\` paths. Use the live successor on the Mac instead.
