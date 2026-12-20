# Mumbai Colleges RCS — MacBook setup

This package is the PlacementHub RCS (Google Messages) sender for India college contacts, prepared for use on a Mac.

## What’s included

| Path | Purpose |
|------|---------|
| `rcs_sender_mumbai_colleges.py` | Main sender (campaign message + poster attach) |
| `sms_config.json` | Timing, daily limit, sender profile, test numbers |
| `mumbai_colleges_tracker.db` | SQLite contacts + campaign delivery tracking |
| `india_college_phones_all_2026-10-15.csv` | Source contact list |
| `Launchers/.../Bizathon_Jan27/` | Bizathon launchers + **Bizathon_Poster.jpg** |
| `shared/requirements.txt` | Python dependencies |
| `shared/wheels/` | Offline wheels (includes macOS arm64 Playwright) |
| `shared/assets/Bizathon_Poster.jpg` | Campaign poster copy |
| `shared/sms_config.mac.example.json` | Example Mac paths for Chrome profile |

Current campaign: **`bizathon_jan27`** (starts from the beginning; cycle limit 300).

## Requirements (Mac)

- macOS with Python **3.12+** (3.12 recommended; wheels included for 3.12 arm64)
- Google Chrome installed
- A phone that can pair **Google Messages for Web** (same as on Windows)

## 1. Unzip

```bash
cd ~/Projects   # or wherever you keep code
unzip Mumbai_Colleges_RCS_Mac.zip
cd Mumbai_Colleges_RCS
```

## 2. Create a virtualenv and install deps from `shared/`

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip

# Prefer offline wheels shipped in this zip:
python -m pip install --no-index --find-links=shared/wheels -r shared/requirements.txt

# If a wheel is missing for your Mac/Python, fall back to PyPI:
# python -m pip install -r shared/requirements.txt
```

Install the Chromium browser used by Playwright:

```bash
python -m playwright install chromium
```

## 3. Mac config paths

Windows paths like `E:\Claudes\...` will not work on Mac.

1. Copy the example config:

```bash
cp shared/sms_config.mac.example.json sms_config.json
```

2. Edit `sms_config.json`:
   - Set `senders[0].profile_folder` to a Mac folder for the Chrome user-data dir, e.g.  
     `~/Library/Application Support/Mumbai_Colleges_RCS/user_data_sms`
   - Keep `daily_limit` at `300` (or change if needed)
   - Keep test number `9860090620` for dry runs

3. In `rcs_sender_mumbai_colleges.py`, confirm the poster path points at the Mac copy, for example:

```python
MESSAGE_ATTACHMENT_PDF = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "shared", "assets", "Bizathon_Poster.jpg",
)
```

(Or keep using `Launchers/7249072620/India_Colleges/Bizathon_Jan27/Bizathon_Poster.jpg`.)

4. Email report config (`GMAIL_APP_CONFIG`) currently points at a Windows JSON path. Update that path on Mac if you use end-of-run email reports, or leave it until you copy `email1001.json`.

## 4. Pair Google Messages

```bash
source .venv/bin/activate
python open_messages_ui.py
```

Scan the QR code with the Android phone that owns **7249072620**. Leave the profile folder the same for later sends.

## 5. Test send (short message)

```bash
source .venv/bin/activate
python rcs_sender_mumbai_colleges.py --test
```

Sends only to the test number in `sms_config.json` (9860090620).

## 6. Live send (300 per cycle, from the beginning)

```bash
source .venv/bin/activate
python rcs_sender_mumbai_colleges.py --live
```

`.bat` launchers under `Launchers/` are Windows-only. On Mac, run the Python commands above (or wrap them in a small `.command` / shell script if you like).

## Poster

The BIZATHON poster is included in both:

- `shared/assets/Bizathon_Poster.jpg`
- `Launchers/7249072620/India_Colleges/Bizathon_Jan27/Bizathon_Poster.jpg`

## Notes

- **Playwright browsers** are not fully portable across OS; always run `python -m playwright install chromium` on the Mac after installing the Python package.
- Do not commit or share Gmail app passwords. Keep secrets outside the zip when possible.
- `logs_and_reports/` is optional runtime output; safe to clear on Mac.
- Windows `.bat` files and `register_runners.py` numbering are for the Windows Claudes launcher system; they are not required on Mac.
