# Inbox Hiring Emailer PublicLI_68 — MacBook transfer pack

First active project from `Run_Daily_Suites_7_Minus_Gomathy_Amatullah_70.bat`
(**Inbox Hiring Emailer PublicLI**).

This zip includes the project **code** plus outside dependencies under `shared/`
(Gmail app-password JSON, DeepSeek key, NVIDIA keys, Brevo, Hiring Post Emailer modules).

## Layout

```
Inbox_Hiring_PublicLI_68_Mac_Transfer/
  README_FOR_MACBOOK.md
  Claudes/
    LinkedIn_Inbox_Hiring_Emailer_PublicLI_68/   ← project code
    shared/                                      ← external deps (keys, email, Zhiring_*)
    setup_mac_links.sh
```

Edge browser profile / logs / temp were **not** copied (Windows-only; recreate on Mac).

## One-time setup on Mac

1. Unzip somewhere permanent.
2. In Terminal:

```bash
cd /path/to/Inbox_Hiring_PublicLI_68_Mac_Transfer/Claudes
chmod +x setup_mac_links.sh
./setup_mac_links.sh
```

3. Python packages:

```bash
python3 -m pip install --upgrade pip
python3 -m pip install selenium webdriver-manager openai
```

4. Install **Microsoft Edge** (script opens LinkedIn posts in Edge InPrivate).

Treat this zip as confidential — it contains Gmail app password and AI API keys.

## How to run

Windows `.bat` files won’t run on macOS. From the project `src` folder:

```bash
cd /path/to/Inbox_Hiring_PublicLI_68_Mac_Transfer/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68/src
python3 -X utf8 Zinbox_hiring_suite.py --check-imap   # verify Gmail app password
python3 -X utf8 Zinbox_hiring_suite.py --dry-run      # scrape + draft, do not send
python3 -X utf8 Zinbox_hiring_suite.py                # full run
```

## Related zip (credentials only)

Milind/Millen Naukri credentials-only pack (no code):
`E:\Claudes\Milind_Naukri_Credentials_Config.zip`
