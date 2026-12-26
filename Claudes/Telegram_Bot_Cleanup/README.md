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
