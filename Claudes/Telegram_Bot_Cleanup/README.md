# Telegram_Bot_Cleanup

Clears Sandeep's chat with the status bot (the bot that sends the status and ACTION lines), as far as Telegram allows.

```
python3 clear_bot_chat.py              # from the newest message down
python3 clear_bot_chat.py --span 600   # look at most 600 message ids back
```

- **Telegram limit:** a bot can delete a message in a private chat only while it is **less than 48 hours old** (both
  the bot's and Sandeep's messages). Older ones must be cleared in the Telegram app: open the bot chat, menu (⋮),
  **Clear history**.
- How: one short marker message gives the newest id; then `deleteMessages` in blocks of 10 from the top. A block fails
  as a whole if any id in it is too old, so a failing block is retried id by id; the run stops after 10 too-old ids in a row.
- Human pace: 6-15 s between API calls. On HTTP 429 it stops (wait 45 min).
- Token and chat id: `~/Downloads/Claudes/telegram_token.txt`, `telegram_chat_id.txt` (never printed, never in the code).
- Not scheduled; run by hand when asked.

History: 25 Dec 2026 first run - ids 490-589 cleared (the last 48 h); ids up to 489 are older (app: Clear history).

## Daily: messages older than 24 hours (user 2026-12-26)
`clear_old_messages.py`, daily **09:30** (`Launchers/scheduled_bot_cleanup.sh`, launchd
`com.sandeep.telegram.botcleanup.daily0930`, hard stop 15 min) deletes every bot-chat message older than 24 h
(the bot's and Sandeep's, also the Windows PC's). `shared/ntfy_gate.py` notes the id + time of each message the
scripts send (`~/Downloads/Claudes/telegram_sent_ids.jsonl`, kept 3 days); ids in a chat only go up, so all ids up to
the newest one that is older than 24 h are deleted. Telegram allows a bot to delete only messages < 48 h old, so each
message is caught by one daily run. No Telegram about it (only FAILED on an error). State: `data/clear_state.json`.
Read anything important (ACTION lines, credentials) within 24 h. First effective run: 28 Dec (the id log starts 26 Dec).
`clear_bot_chat.py` (by hand, everything < 48 h) stays as before.
