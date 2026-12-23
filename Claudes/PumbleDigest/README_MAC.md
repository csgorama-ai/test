# Pumble Digest on macOS

Summarises Pumble DM conversations with DeepSeek and lists action items (open or closed).
Pure Python, no packages to install.

## 1. One-time setup

**Python 3.10 or newer.** Check in Terminal:

```bash
python3 --version
```

If it prints 3.9 or lower (or the command is missing), install a newer one from https://www.python.org/downloads/
or with Homebrew: `brew install python`.

> If you installed from python.org and later see `CERTIFICATE_VERIFY_FAILED`, open
> `Applications > Python 3.x` in Finder and double-click **Install Certificates.command**.

**Unzip** the folder anywhere, for example `~/Documents/PumbleDigest`. Then in Terminal:

```bash
cd ~/Documents/PumbleDigest
chmod +x run.sh run_team.sh
xattr -dr com.apple.quarantine .      # only needed if macOS blocks the scripts
```

## 2. Add your keys

**If you used `PumbleDigest_mac_full.zip`, your `.env` is already inside. Skip to step 3.**
(Check with `ls -a`; `.env` is a hidden file.)

The smaller `PumbleDigest_mac.zip` has no keys. Create `.env` from the template:

```bash
cp .env.example .env
open -e .env
```

Fill in the values (no quotes, no spaces around `=`), then save:

```
PUMBLE_API_KEY=...
DEEPSEEK_API_KEY=...
DEEPSEEK_API_KEY_2=...        # optional fallback key
```

`.env` is a hidden file. In Finder press Cmd+Shift+. to show hidden files.
Never email or share this file.

Where the keys come from:
- **Pumble key:** Pumble > API (left sidebar) > Add API key. It can send and delete messages as you,
  so delete it in Pumble when you no longer need it.
- **DeepSeek keys:** your DeepSeek account. You can also copy your existing `.env` from the Windows PC
  using AirDrop or a USB drive.

## 3. Run

```bash
./run.sh                 # default channel (shreekar), last 14 days
./run.sh saad            # another channel from channels.json
./run.sh saad 30         # another channel, last 30 days
./run_team.sh            # one report per developer from team.json, last 14 days
./run_team.sh 30
python3 run_digest.py --list                                   # list channel names
python3 run_digest.py shreekar --from 2026-12-01 --to 2026-12-09
```

Run these from Terminal. Double-clicking a `.sh` file on a Mac opens it in an editor instead of running it.

Reports are written to `output/<name>_<from>_to_<to>/` and opened when finished
(`digest_*.md`, `action_items_*.csv`, `transcript_*.csv`, `digest_*.json`).
Dates are in IST.

## 4. Change the default channel or add channels

- Default channel and days: edit the first lines of `run.sh` (`DEFAULT_CHANNEL`, `DEFAULT_DAYS`).
- Channel names: edit `channels.json`, one line per channel: `"name": "channelId"`.
  To find IDs run `python3 -m pumble_digest channels`.
- Developers and their chats: `team.json`.

## 5. Troubleshooting

| Problem | Fix |
|---|---|
| `python3: command not found` | Install Python (step 1). |
| `Permission denied: ./run.sh` | `chmod +x run.sh run_team.sh` |
| "cannot be opened because it is from an unidentified developer" | `xattr -dr com.apple.quarantine .` |
| `CERTIFICATE_VERIFY_FAILED` | Run **Install Certificates.command** (step 1). |
| `PUMBLE_API_KEY is not set` or HTTP 401 | Check `.env` is in the same folder as `run_digest.py`; create a new Pumble key if needed. |
| `DEEPSEEK_API_KEY is not set` | Add it to `.env`. |
| HTTP 403 from Pumble | The key's user must be a participant of that DM. |

## 6. Privacy

The chat text for the chosen date range is sent to DeepSeek to build the summary.
The folder `output/` (and `raw/` if present) holds private conversations, so keep them out of shared or synced folders.

## 7. On this Mac (added 2026-12-22)
- Folder: `/Volumes/Seagate/Claudes/PumbleDigest`. Run with `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`.
- `--telegram`: after the reports are written, the report folder is zipped (`output/<folder>.zip`) and sent on Telegram.
- Pacing (house rule): Pumble API reads 6-15 s apart; DeepSeek one chat at a time. A team run therefore takes longer.
- Scheduled daily at **05:45** (`com.sandeep.pumble.digest.daily0545`) via `/Volumes/Seagate/Launchers/scheduled_pumble_digest.sh`:
  team reports for the last 14 days (`DAYS=` at the top of that file), hard stop 90 min, Telegram "FAILED" on any error.
- `.env`, `api_keys.json`, `deepseek.json`, `raw/`, `output/` are kept out of the GitHub backup (`/Volumes/Seagate/.gitignore`).
