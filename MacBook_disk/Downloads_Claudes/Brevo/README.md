# Brevo (MacBook): old multi-account Brevo sender set and daily-quota tracker

Brevo (email API) was the sender for the college / faculty campaigns when each account had a small daily limit. This folder holds one
`mail_config.json` per Brevo account, a SQLite tracker of how many mails each account sent today, and small scripts to see or reset usage.
College campaigns now use Elastic Email (`~/Downloads/Claudes/elasticmail`), so this folder is mostly kept for reference.

## Status
**Archived / reference.** Not scheduled (no launchd job or helper script runs it). Still referenced by:
- `/Volumes/Seagate/Claudes/Whatsapp/brevo_email_sender.py` (adds this folder to `sys.path`; the WhatsApp project is itself unused).
- `check_brevo_usage.py` imports `campaign_email_sender` from `CRM/Colleges/India/FacultyScraper` (the old Brevo campaign sender).
The LinkedIn CV emailer and `Instagram_Automation` use Brevo through the Seagate copy (`/Volumes/Seagate/Claudes/Brevo`, one account), not this folder.

## Main files
| Path | What |
|---|---|
| `Brevo/<account email>/mail_config.json` | Per-account Brevo SMTP / API settings: 7 accounts (jain1002/1003/1004/1005/104 sandeep, lawcarelegal20, sandeepjain200019). Keys inside, not shown |
| `inactive_accounts/` | 2 retired accounts (jain105sandeep, support.placementhub@placementhub.online), same layout |
| `College_Only/placementhubsupport@gmail.com/` | Config for the college-only sender |
| `Your SMTP Settings.txt` | Pasted SMTP settings (contains secrets, not read or shown) |
| `Brevo2.zip` | Backup of 6 more account configs (Aug 2026) |
| `Brevo/brevo_config.py` (`.sh`, `.bat`) | Paste Brevo SMTP / API details, writes `mail_config.json` |
| `brevo_tracker.py`, `brevo_tracker.db` | Table `brevo_usage` (sender, date, sent_count, failures); day resets at Brevo time (IST minus 5:30) |
| `check_brevo_usage.py` (`Check_Brevo_Usage.sh` / `.bat`) | Prints each account's daily usage and quota |
| `reset_brevo_usage.py` | Empties `brevo_usage` |
| `Cleanup_Cache_Temp.command` | Standard cache cleanup |

## How to run
Mac: `./Check_Brevo_Usage.sh` (needs `CRM/Colleges/India/FacultyScraper` and the Brevo SDK; may fail if those changed). Windows: `Check_Brevo_Usage.bat`.
Add an account: `Brevo/brevo_config.sh` (Mac) or `brevo_config.bat`.

## Pair on both disks
- Live copy: `/Volumes/Seagate/Claudes/Brevo` (symlink to `shared/Brevo`), holding only `quizsandeep@gmail.com`, used by the scripts above.
- This copy: the older multi-account set plus tracker. Different accounts, no overlap.
