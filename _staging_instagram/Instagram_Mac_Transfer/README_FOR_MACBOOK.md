# Instagram projects — MacBook transfer pack

This zip packages the three Instagram automation projects from Windows (`E:\Claudes`) plus the shared keys/scripts they depend on.

## What’s inside

```
Instagram_Mac_Transfer/
  README_FOR_MACBOOK.md          ← you are here
  Claudes/                       ← keep this folder name (code looks for "Claudes")
    Excis/                       ← Excis Instagram comments (jain35)
    Instagram_Automation/        ← like & comment (jain35)
    Instagram_College_Comments/  ← college campaign (PlacementHub + internsafar)
    shared/                      ← keys, LLM helper, email configs used by all three
    setup_mac_links.sh           ← run once after unzip
```

### Accounts / campaigns

| Project | Account(s) | What it does |
|---|---|---|
| `Instagram_College_Comments` | PlacementHub (Brave on Windows) + **internsafar** (Edge on Windows) | Same college / PlacementHub competition campaign; shared DBs skip already-done colleges |
| `Excis` | **jain35** | Comments on `@excis_compliance` |
| `Instagram_Automation` | **jain35** | Like & comment suite |

## One-time setup on Mac

1. Unzip somewhere permanent, e.g. `~/ClaudesTransfer/`.
2. Open Terminal:

```bash
cd ~/ClaudesTransfer/Instagram_Mac_Transfer/Claudes
chmod +x setup_mac_links.sh
./setup_mac_links.sh
```

3. Python 3.10+ with packages:

```bash
python3 -m pip install --upgrade pip
python3 -m pip install selenium webdriver-manager openai
```

4. Browsers
   - Install **Firefox** (Excis + Instagram_Automation use Marionette / geckodriver).
   - For college comments, use Chrome/Brave/Edge as available; Windows profile folders were **not** copied (they don’t work on Mac). Log into Instagram fresh in a new local profile.
5. Secrets are already under `shared/` (`nvidia_keys`, `keysai`, `json/email1001.json`, Brevo config). Treat this zip as confidential.

Optional env overrides:

```bash
export NVIDIA_KEYS_DIR="$PWD/shared/nvidia keys2"
export DEEPSEEK_API_KEY="..."   # if you prefer env over keysai/deepseek_key.json
```

## How to run (Mac)

Windows `.bat` files won’t run on macOS. Call Python directly from each project’s `src` folder.

### Excis (jain35)

```bash
cd ~/ClaudesTransfer/Instagram_Mac_Transfer/Claudes/Excis
# Start Firefox with Marionette yourself, logged in as jain35, then:
cd src
python3 -X utf8 excis_suite.py
```

Config: `config/run_settings.json`  
DB (kept): `data/excis_comments.db`

### Instagram like & comment (jain35)

```bash
cd ~/ClaudesTransfer/Instagram_Mac_Transfer/Claudes/Instagram_Automation/src
python3 -X utf8 Zinstagram_suite.py
```

### College comments — PlacementHub / internsafar

```bash
cd ~/ClaudesTransfer/Instagram_Mac_Transfer/Claudes/Instagram_College_Comments/src

# PlacementHub-style college comments (Brave path on Windows)
python3 -X utf8 college_suite.py

# Internsafar Edge comments
python3 -X utf8 college_suite_edge.py

# Competition campaign (shared DB with PlacementHub)
python3 -X utf8 college_suite_edge_competition.py

# Competition DMs
python3 -X utf8 college_suite_dm.py
```

Preview without browser (where supported):

```bash
python3 -X utf8 college_suite_edge_competition.py --preview
```

Configs: `config/run_settings*.json` and `campaigns/placementhub_bcc_2026/campaign.json`  
DBs (kept): `data/college_comments.db`, `campaigns/placementhub_bcc_2026/data/college_comments.db`

## What was cleaned before zipping

Applied **only** to this transfer copy (your live Windows projects were not deleted):

- Removed `__pycache__` / `*.pyc`
- Cleared previous-run logs and screenshots under `logs_and_reports/`
- **Excluded** Windows browser profiles (`brave_profile`, `edge_profile`, `avast_profile` — ~2 GB, useless on Mac)

**Kept:** all scripts, configs, CSVs, campaign JSON, and SQLite databases.

## Mac caveats

- Paths that hard-coded `E:\Claudes\...` were adjusted in **this transfer copy** so they resolve from the `Claudes` folder / `shared/`.
- Speech (`winsound`), Windows-only process helpers, and `.bat` launchers need Mac alternatives or can be ignored.
- `register_runners.py` is included under `shared/` for reference; Mac runs don’t need it.
- Expect to re-login Instagram and tweak browser binary paths in config if a browser isn’t found.

## Security

This archive contains API keys and email app passwords. Do not upload it to public git remotes or shared drives without encryption.
