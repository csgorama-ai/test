# Telegram_Joined_Cleanup: delete "<name> joined Telegram" chats

Telegram creates a chat (and an alert) every time one of Sandeep's phone contacts joins Telegram; there are a great
many and most are people he does not know. This project deletes those chats automatically through Telegram Web in
its own Firefox. Built 2026-12-14 (TASKS.md task 5).

Last updated: 2026-12-14.

## What it does

| Step | What the script does |
|---|---|
| Open | Firefox with `firefox_profile/` (Marionette 2834, separate from the Instagram Firefox), web.telegram.org/k |
| Find | chat list rows whose last message is "<name> joined Telegram" |
| Check | opens the chat, confirms the header shows that chat, and that it holds **no real message** (only Telegram's "No messages here yet" placeholder); anything else is kept |
| Delete | chat menu (top right) -> "Delete Chat" -> confirm (deletes it on this account only) |
| Pace | 8-15 s between deletions, 6-15 s page pauses; one Firefox, one tab (AGENTS.md section 3) |

Never deleted: chats with any real message, groups / channels without the joined notice, a chat that did not open
correctly (skipped).

## Files

| Path | What |
|---|---|
| `cleanup_joined.py` | the cleanup |
| `firefox_profile/` | the logged-in Telegram Web session (QR login once, 2026-12-14); keep it |
| `logs/cleanup_*.log` | one log per run |
| `/Volumes/Seagate/Launchers/scheduled_telegram_cleanup.sh` | scheduled run (10-minute hard stop; Telegram only when something was deleted) |
| `~/Downloads/Claudes/helper_scripts/telegram_cleanup_scheduled_daily2200.command` | opened by launchd; closes its own window |
| `~/Library/LaunchAgents/com.sandeep.telegram.cleanup.daily2200.plist` | schedule: daily 22:00 |

Uses `/Volumes/Seagate/Claudes/scripts/ig_mac_firefox.py` (launch / attach Firefox) and the alert gate.

## Usage
```
cd /Volumes/Seagate/Claudes/Telegram_Joined_Cleanup
python3 cleanup_joined.py --dry-run --max 20        # list matching chats, delete nothing
python3 cleanup_joined.py --max 5                   # delete at most 5
python3 cleanup_joined.py --hard-stop-minutes 30    # e.g. one longer run to clear the old backlog
```
If the chat list is not visible: open the Firefox window and log in again (Telegram -> Settings -> Devices -> Link
Desktop Device -> scan the QR).

## History
- 2026-12-14: built; QR login; dry run found 9 joined chats on the first screen; test deleted 5 (Leander EEE Noodles,
  Icici Direct Prashant Gupta, Cex Bhopal Store, Mangilal Choudhary Star Insurance, Marshall Sarky Oyo), confirmed
  gone after a reload; 6 real chats untouched. Scheduled daily 22:00, 5-minute hard stop; raised to 10 minutes the same day (user; about 30-40 chats a run).

## Open
- The old backlog clears over days at 10 minutes a day (user 2026-12-14: low priority, that is fine).
- Some long contact names do not match the header exactly and are skipped (safe, but left in the list).
