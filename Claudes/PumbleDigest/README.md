# Pumble Digest

Summarises Pumble DM conversations and extracts action items (task, owner, due date, source message).
Pure Python 3.10+, no dependencies.

## Two ways to get the data

1. **Saved Swagger JSON (no key stored anywhere).** Follow the export guide, save each `/listMessages`
   response as `.json` in a folder, plus `/listUsers` as `users.json`.
2. **Live API.** Put your key in `.env` and let the tool fetch it.

## Usage

```powershell
# from saved JSON
python -m pumble_digest digest --input raw --from 2026-12-01 --to 2026-12-08

# live
copy .env.example .env          # then paste PUMBLE_API_KEY
python -m pumble_digest channels                      # find the DIRECT channel id
python -m pumble_digest digest --channel-id <ID>      # fetch + digest
python -m pumble_digest fetch --channel-id <ID> --out raw   # just save raw JSON

# AI-written summary (sends transcript text to the provider)
$env:ANTHROPIC_API_KEY="..."
python -m pumble_digest digest --input raw --llm anthropic --model <model-name>
```

Try it now with the bundled sample: `python -m pumble_digest digest --input samples`

Outputs in `output/`: `digest.html` (coloured status badges, filter by status/owner, search), `digest.md`,
`digest.json`, `action_items.csv`, `transcript.csv` (IST column added, original timestamp kept).

## Action items in the report

- **Status:** Blocked, Open, In progress, Unclear, Done, Cancelled (older JSON with `closed` is read as Done).
- **Dates:** each action shows when it was raised, its due date, and the date of the message that shows its
  current status (the "latest update"). Dates come from the message IDs, not from AI text.
- **Status as of:** the end of the requested range (never later than today). Days open and days overdue are
  counted to that date. Overdue actions, blocked and unclear ones are listed under "Needs attention".
- Markdown groups open actions by owner; done/cancelled are listed separately with the date they closed.
- Each action has a reference (`A1`, `A2`, ...) that is the same in the HTML, Markdown and CSV.
- In LLM mode, long chats are analysed in parts; actions still active from earlier parts are passed to later parts
  so progress updates the same item instead of creating a duplicate.

## Modes

- **Heuristic (default):** offline, phrase matching ("can you", "I'll", "please", dates like "Friday", "tomorrow").
  Gives stats, decisions, unanswered questions and candidate action items. Not a true summary.
- **LLM (`--llm`):** written summary, decisions, action items with owners. Long chats are chunked.

## Caveats

- `--from/--to` are IST by default (`--utc` to change). Filtering is done locally; the API has no date filter.
- Pagination: the Swagger schema does not define the next-cursor format. The client only follows a cursor the API
  actually returns, and warns "may be PARTIAL" otherwise. Check this against your real response.
- The API base URL and response shapes come from the export guide; the live client is untested against Pumble.
- The API key can send/edit/delete messages. Never commit `.env`; delete the key in Pumble when done.
- Always review action items and owners; owner guesses are marked by confidence.

## My DM channel IDs

Channel IDs are not secrets, but they identify private conversations, so keep this repo private.

| Channel ID | Type | Participants |
|---|---|---|
| 6a58b8b1316c804d04a4a078 | DIRECT | Clockify (by CAKE.com), Sandeep Jain |
| 6a58b8b1301ccaeb1a829b03 | DIRECT | Plaky (by CAKE.com), Sandeep Jain |
| 6a58baac73f733940b38bfe0 | DIRECT | Sandeep Jain, Pumblebot |
| 6a58ccea3130c767070a7b47 | DIRECT | Saad, Sandeep Jain |
| 6a6071d346f029e38dc503c7 | DIRECT | Shreekar, Sandeep Jain |
| 6ac604dad2448da6e1b2fe35 | DIRECT | SakshiHingamire, Sandeep Jain |
| 6af4515861aa44d2dd59a6c7 | DIRECT (group) | Shreekar, SakshiHingamire, Sandeep Jain, Krushna Chavan, Aniket Kulkarni |
| 6b1060a265ab0be0ff1916a0 | DIRECT | AI Assistant, Sandeep Jain |
| 6b16645f3e0bd195c0299968 | DIRECT | Krushna Chavan, Sandeep Jain |
| 6b17b4d023201e6fbb1785ac | DIRECT | Ayera Mariyam, Sandeep Jain |
| 6b1985238b880e66a05ca65a | DIRECT | API, Sandeep Jain |
| 6b223b25049c568daa3090d9 | DIRECT | Aniket Kulkarni, Sandeep Jain |

## DeepSeek (used so far)

Put `DEEPSEEK_API_KEY` (and optionally `DEEPSEEK_API_KEY_2` as a fallback) in `.env`, then:

```powershell
python -m pumble_digest fetch  --channel-id <ID> --out raw/<name>
python -m pumble_digest digest --input raw/<name> --from 2026-11-26 --to 2026-12-09 `
  --llm deepseek --model deepseek-chat --out output/<name>_llm
```

Pagination (verified against the live API): `cursor` is a message ID, `strategy` is `BEFORE|AFTER|AROUND`,
and the response carries `hasMoreBefore`. The client pages backwards until it is false.

## One-command launcher

```powershell
run.bat                      # double-click: runs the default channel (set at the top of run.bat)
run.bat shreekar             # last 14 days
run.bat saad 30              # last 30 days
python run_digest.py shreekar --from 2026-12-01 --to 2026-12-09
python run_digest.py --list
```

Mnemonics are in `channels.json`. To add one, add a line `"name": "channelId"`.
Output goes to `output/<name>_<from>_<to>/`. `run.bat` opens the HTML report when it finishes.

## Developer reports (one per person)

```powershell
run_team.bat                 # double-click: last 14 days, opens the output folder
run_team.bat 30              # last 30 days
python run_digest.py --team --from 2026-12-01 --to 2026-12-21
```

Developers are in `team.json` (currently Aniket, Sakshi, Shreekar, Krushna, Ayera). Every Pumble channel with at
least one of them as a member is included: their DMs, group DMs and public channels such as #general and
#calling-college. Channels in `exclude_channels` are skipped (default: `credentials`, so passwords are never sent to
the LLM), as are channels with no messages since the start date. Each channel is fetched (only back to the start
date) and analysed once; then each developer gets a report with:

- every action they own in any listed chat, labelled with the chat it came from;
- unassigned actions from their own DM, and "everyone" actions from channels they are a member of;
- summary, key points and decisions from their own DM.

Actions shared by several people (e.g. "Shreekar, Aniket Kulkarni") appear in each of their reports.
`aliases` in `team.json` catch spelling variants in chat (e.g. "Krishna" for Krushna).
Output: `output/team_<from>_to_<to>/<Name>/` (HTML, Markdown, CSV, JSON) and `chats/` with one digest per chat.
To add a developer, add their DM to `channels.json` and a line to `team.json` (`chat` = their DM mnemonic).
