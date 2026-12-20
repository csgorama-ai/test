# Claudes/shared: the alert gate and the shared browser profiles
Things every project under `Claudes/` uses. The main file is `ntfy_gate.py`: the one gate every alert passes through, so
Sandeep gets one combined Telegram message per 2 hours instead of many. Also here: the shared Firefox profile for
jain35, shared key folders and a few helpers copied for the Instagram projects.
Last updated: 2026-12-14.
## What the alert gate does
| Step | What |
|---|---|
| 1. Caller | A script calls `ATS/shared/common.py` `notify()` (or `Twitter_Campaigns/shared/ntfy_notifier.py`, `ATS/shared/ask_user.py`, `ATS/ResponseHandler/handle_responses.py`). It calls `gate_send(title, message, send_fn)`. |
| 2. Filter | `is_conclusion()`: only the conclusion of a job passes. Titles with start / progress / running / waiting / warning / retry / error / failed / crashed / stopped / blocked / skipped / needs sign-in are dropped (errors go to the daily failure report instead). The daily "Failures (24 h)" message always passes. |
| 3. "Nothing to report" | Dropped by `_NOTHING` (2026-12-12): "no new messages", "nothing new", "0 applied", "finished: 0 comments" and similar. |
| 4. Queue | What passes is appended to `ntfy_queue.jsonl`. |
| 5. Window | One combined message per 2 hours (`WINDOW`), all modules together. If the last send was less than 2 hours ago the items stay in the queue. |
| 6. Send | When the window is free, all queued items go out as ONE message to Telegram, bot `@SandeepMacbot`. Long text is split at 4000 characters. |
| 7. Email | Only when Telegram fails: one digest email from the Gmail account to itself, with everything queued. At most one digest per hour unless forced with `--email`. |
| ntfy | STOPPED completely on 2026-12-13 (`NTFY_OFF = True`). `send_fn` is never called. Callers did not change. |
Hourly at :40 launchd runs `ntfy_gate.py` with no options (`Launchers/ntfy_queue_flush_hourly.command`). That sends whatever is
queued once the window is free. Output is in `Launchers/logs/ntfy_queue_flush.log` (`sent: True` / `sent: False`).
## Files
| Path | What |
|---|---|
| `ntfy_gate.py` | the gate (above) |
| `ntfy_gate_state.json` | `last_sent` (time of the last combined message) and `last_email` |
| `ntfy_queue.jsonl` | messages waiting for the next send: time, title, message, reason |
| `ntfy_gate.lock` | file lock, so two scripts never send at the same time |
| `ntfy_pause.json` | old pause file from 2026-12-12 (expired 2026-12-13 05:35); no effect now that ntfy is off |
| `ntfy_gate.py.bak_YYYYMMDD*` | backups before each change |
| `~/Downloads/Claudes/telegram_token.txt`, `telegram_chat_id.txt` | the bot token and chat id (not in this folder, not copied here) |
| `ATS/email_config729.json` | the Gmail account used for the digest email (app password; not copied here) |
| `firefox_profile_jain35/` | shared Firefox profile for the jain35 account (browser profile: listed by name only, do not open while a script runs) |
| `nvidia_keys/`, `nvidia keys2/` | NVIDIA key files (`key1.json` ... and `key-01.json` ... for `scripts/nvidia_llm.py`), plus `nvidia_keys/deepseek.json` |
| `keysai/deepseek_key.json` | DeepSeek key used by the Instagram projects |
| `json/email1001.json` | Gmail app-password profiles for the Instagram summary email |
| `Brevo/Brevo/<account>/mail_config.json` | Brevo mail config for the Instagram projects |
| `scripts/` | `nvidia_llm.py` (shared LLM helper), `ig_human_pace.py` (human pacing and Instagram block guard), `ig_mac_firefox.py` |
| `register_runners.py` | Windows `.bat` launchers only; not needed on the Mac |
| `SHARED_CONTENTS.md` | what was copied here for the three Instagram projects (Excis, Instagram_Automation, Instagram_College_Comments) |
| `CLEANUP_STAGING_ONLY.txt` | note about the Windows transfer copy; not used |
The ATS project has its own copies of the key folders in `ATS/shared/` (it runs without `Claudes/`).
## Usage
```
cd /Volumes/Seagate/Claudes/shared
python3 ntfy_gate.py                  # send the queue now if the 2-hour window is free (what launchd does at :40)
python3 ntfy_gate.py --email          # force: email everything queued as one digest, then clear the queue
python3 ntfy_gate.py --pause-hours 6  # write ntfy_pause.json (ntfy only; no effect while NTFY_OFF is True)
python3 ntfy_gate.py --resume         # delete ntfy_pause.json
```
From Python: `from ntfy_gate import gate_send; gate_send(title, message, send_fn)`. It never raises.
`python3 ntfy_gate.py` sends a real Telegram message if the queue is not empty; do not run it as a test.
## Schedule
Hourly at :40 (`~/Library/LaunchAgents/com.sandeep.ntfy.queue.hourly.plist`, IST). The combined message goes out at the
first :40 run after the 2-hour window has passed, or at once when a script sends a conclusion and the window is free.
## History
- 2026-12-11: gate built after about 30 LinkedIn failure messages in a burst made ntfy.sh hold the topic. One ntfy per
  30 minutes, conclusions only, Telegram added (`@SandeepMacbot`), email only if both fail.
- 2026-12-12: window changed from 30 minutes to 2 hours; "nothing to report" messages dropped (`_NOTHING`); pause option
  (`--pause-hours`, `--resume`) added.
- 2026-12-13: ntfy stopped completely (`NTFY_OFF = True`); Telegram only; email only when Telegram fails.
## Open
- The docstring and some comments in `ntfy_gate.py` still say "30 minutes"; the code uses 2 hours.
- The `ntfy_*` names, `send_pending()` and the ntfy topic settings in `ATS/config/settings.json` are unused while `NTFY_OFF` is True.
- `ntfy_queue.jsonl` holds 3 waiting messages at the time of writing; they go out in the next free window.
- The failure message "Failures (24 h): none" is sent every day; it could be dropped if "no failures" should count as nothing to report.
