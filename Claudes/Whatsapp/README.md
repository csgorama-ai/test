# Whatsapp (Seagate): old WhatsApp / RCS / SMS campaign tools for college contacts (Windows era)

Older PlacementHub campaign project. It sends WhatsApp messages (browser automation) and RCS / SMS messages through Google Messages for
Web to college contact numbers, and emails through Brevo. Contact lists and delivery results are kept in SQLite trackers (IIC, Karunya,
general). The currently used replacements are `Mumbai_Colleges_RCS`, `WhatsApp_Posters` and `WhatsApp_New_Message_Alerts`.

## Status
**Archived / parked.** Not scheduled (grep of LaunchAgents, Launchers, helper_scripts: no match). RCS sending is STOPPED since 2026-12-22 (the live RCS project is
`Mumbai_Colleges_RCS`). The `.bat` launchers and script paths still point to `/Users/sandeepjain/Downloads/Claudes/Whatsapp`, which is not where the code is now.

## Main files
| Path | What |
|---|---|
| `whatsapp_sender.py`, `whatsapp_sender_iic.py` | WhatsApp Web senders (general / IIC list) |
| `brevo_email_sender.py` | Email campaign sender via Brevo (uses `~/Downloads/Claudes/Brevo`) |
| `RCS/google_messages_sender.py`, `rcs_sender_iic.py`, `karunya_messages_sender.py` | RCS / SMS senders (Playwright, Google Messages for Web) |
| `RCS/delete_messages_<phone>.py`, `RCS/sms_config.json` | Delete sent messages per phone (7249072620, 8275472153, 9860090620); settings: delay, batch, senders |
| `RCS/Launchers/<phone>/` | `.bat` launchers (send IIC RCS, Karunya SMS, open browser profile) |
| `Launchers/*.bat` | WhatsApp send, Brevo send, dry run, delivery report (Windows) |
| `whatsapp_tracker.db`, `iic_whatsapp_tracker.db`, `karunya_tracker.db` | Trackers: campaigns, candidates, campaign_deliveries, ignore_list (phone numbers, personal data) |
| `Contact18Jul.csv`, `Internship - PlacementHub - EdTech SaaS.*`, `whatsapp_delivery_report.xlsx` | Contact lists and report |
| `import_*.py`, `query_db.py`, `reset_iic.py`, `search_shreekar*.py` | Import, query and one-off helpers |
| `user_data/`, `RCS/user_data_sms*/` | Chrome browser profiles (WhatsApp / Google Messages logins). Not inspected, keep private |

## How to run
Windows: `Launchers/*.bat`, `RCS/Launchers/<phone>/*.bat`. Mac: no Mac launchers; run the `.py` files by hand only if needed (paths need updating). Prefer the live projects named above.

## Pair on both disks
- Live (the only one with code, DBs, CSVs): this Seagate folder.
- `~/Downloads/Claudes/Whatsapp`: only empty skeleton (0 B): empty `Launchers/`, `RCS/Launchers/<phone>/` and empty browser-profile folders (`user_data`, `RCS/user_data_sms*`), left from the 2026-12-06 move. Nothing to use there.
