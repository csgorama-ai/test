# Brevo (Seagate): Brevo mail config used by the LinkedIn CV emailer and the Instagram summary email

`/Volumes/Seagate/Claudes/Brevo` is a symlink to `/Volumes/Seagate/Claudes/shared/Brevo`. This README lives in `shared/Brevo`.
The folder holds only the config of ONE Brevo sender account (`quizsandeep@gmail.com`). Scripts on the Seagate disk read that
config to send mail through Brevo. College campaigns no longer use Brevo (they use Elastic Email, `~/Downloads/Claudes/elasticmail`).

## Status
**Live (config only, no code).** Two users, verified with grep:
- `Instagram_Automation` (`src/Zinstagram_config.py`, `BREVO_CONFIG_PATH`) reads `Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` for its end-of-run summary email.
- LinkedIn CV emailer (`LinkedIn_Inbox_Hiring_Emailer_PublicLI_68`, scheduled via `/Volumes/Seagate/Launchers/scheduled_inbox_hiring.sh`)
  sends bulk applications through Brevo using `send_application_email_brevo` in `_archived_hiring_emailers/.../Zhiring_utils.py`;
  its config path comes from the emailer settings (`brevo_mail_config_path`). Which account file it points to: unclear.

## Main files
| Path | What |
|---|---|
| `Brevo/quizsandeep@gmail.com/mail_config.json` | Brevo SMTP / API settings for this sender. Keys inside, not shown |
| `Cleanup_Cache_Temp.command` | Standard cache cleanup (run daily 04:00 by `Launchers/cleanup_caches.py`) |

## How to run
Nothing to run here. Never commit or share `mail_config.json` (the Seagate disk is backed up to a public GitHub repo; check `/Volumes/Seagate/.gitignore` excludes it).

## Pair on both disks
- Live copy for the Seagate scripts: this one (`quizsandeep@gmail.com` only).
- `~/Downloads/Claudes/Brevo` (MacBook disk) is the older multi-account set (7 accounts + 2 inactive + 1 college-only, usage tracker, check scripts) from the Windows era. See its README. The two folders hold different accounts; `quizsandeep@gmail.com` is not in the MacBook copy.
