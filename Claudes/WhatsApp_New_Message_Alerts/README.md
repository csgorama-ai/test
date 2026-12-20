# WhatsApp_New_Message_Alerts: new WhatsApp messages by email
Checks the WhatsApp Mac app for new incoming messages in unarchived chats every 2 hours and emails them to Sandeep.
It reads a copy of the app's local database. WhatsApp itself is never touched: nothing is marked read, no chat is unarchived.
Last updated: 2026-12-14.
## What it does
| Case | What the script does | Sandeep |
|---|---|---|
| New messages | One email: chat, sender (saved contact name, else business / display name), phone number when known, time, text (media shown as [Image], [Voice message], ...) | email to the recipient in `config.json` |
| No new message | Sends a "no new messages" notice at most once per quiet period (`no_message_ntfy_hours`, minimum 4 h) through `shared/ntfy_gate.py` | since 2026-12-13 the gate sends only to Telegram, and it drops "no new messages" results, so nothing arrives |
| First run | Sets the starting point (last message number) and reports nothing | - |
| Ignored | Archived chats, removed or hidden chats, Status feed (`@broadcast`), your own messages, group events and system notices | - |
Groups are included (`include_groups`). Text is cut at `max_text_chars` (2000).
## Files
| Path | What |
|---|---|
| `whatsapp_new_message_alert.py` | the checker |
| `config.json` | WhatsApp container path, sender and recipient email, email config path, ntfy helper folder, `no_message_ntfy_hours` (4), `include_groups`, `max_text_chars` |
| `data/state.json` | `last_pk` (last message seen), `quiet_since`, `last_check` |
| `logs/whatsapp_alerts.log` | one line per check |
| `Check_WhatsApp_New_Messages.command` | runs the script; keeps the window open 60 s only when started by hand |
| `/Volumes/Seagate/Launchers/logs/scheduled_whatsapp_alerts.log` | log of the scheduled runs |
| `~/Downloads/Claudes/helper_scripts/whatsapp_alert_scheduled_hourly.command` | opened by launchd in Terminal (Terminal can read the Seagate disk and WhatsApp's data); closes its own window |
| `~/Library/LaunchAgents/com.sandeep.whatsapp.alerts.hourly.plist` | the schedule (the name still says hourly) |
Mail is sent by SMTP from the sender address in `config.json`; the app password comes from the file named in `email_config_path`
(not copied here). The "no new messages" notice goes through `~/Downloads/Claudes/ntfy/ntfy_notify.py`, which calls
`/Volumes/Seagate/Claudes/shared/ntfy_gate.py` (one combined message per 2 hours, Telegram only, email only if Telegram fails).
## Usage
```
cd /Volumes/Seagate/Claudes/WhatsApp_New_Message_Alerts
python3 whatsapp_new_message_alert.py                    # normal check (what the schedule does)
python3 whatsapp_new_message_alert.py --dry-run          # print what would be sent; send nothing, keep state
python3 whatsapp_new_message_alert.py --since-hours 24   # test: report the last 24 h of unarchived messages
zsh Check_WhatsApp_New_Messages.command                  # same as the normal check
```
Reads only the local WhatsApp database copy. No website is opened, so the human-speed rule
(`~/Downloads/Claudes/AGENTS.md` section 3) is not an issue here.
## Schedule
Every 2 hours at :05 (00:05, 02:05 ... 22:05), launchd `com.sandeep.whatsapp.alerts.hourly`. The quiet-period logic gives
one "no new messages" notice per 4 hours, however often the check runs.
## History
- Built as an hourly check; now every 2 hours (12 runs a day).
- 2026-12-12: the gate drops "nothing to report" messages such as "WhatsApp: no new messages".
- 2026-12-13: ntfy stopped completely; every alert goes to Telegram only. The log still shows "sending ntfy" every 2 hours
  (10:05 to 00:05 on 13-14 Dec) because the script does not know the gate drops it.
## Open
- The email goes out from `jainsandeep729@gmail.com`. `config.json` says this is for testing, until a new app password is ready.

- 2026-12-14: the "no new messages" notice is no longer sent at all (log line "No new messages." only).
