# Firefox LinkedIn Jobs Automation - Sandeep (79)

LinkedIn Easy Apply for Sandeep on **Firefox**.
Derived from `LinkedIn_JobsAutomation_Sandeep`. Shared job DB/modules still come from `E:\Claudes\LinkedIn_JobsAutomation`.

## Launcher

`batch\LinkedIn_EasyApply_Jobs_SandeepFirefox_79_79.bat`

- Firefox user data: `firefox_user_data\` (own folder, own login; first run: sign in to LinkedIn once and save password in Firefox)
- Marionette port: **2828** (default)
- Config: `config\account_firefox.json`
- Logs: `logs_and_reports\` (git-ignored)

No LinkedIn password is stored in project files. Session uses cookies saved in `firefox_user_data\`.
## Mac transfer

External deps needed for Easy Apply are copied under `shared/` (see `README_MAC.md`).
Zip this whole project folder (include `shared/keysai`, `shared/nvidia_keys`, and `firefox_user_data` if present).
Path rewrites for Mac are still TODO.

