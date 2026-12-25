# CRM (Seagate): shared Naukri config and company-exclusion DB (links to the MacBook CRM)

Small support folder. It only holds the files the Naukri scripts read from `Claudes/CRM/Configs`. The real company and college
databases are on the MacBook disk (`~/Downloads/Claudes/CRM`).

## Status
**Helper / support, live.** Read by the Naukri projects (`Naukri_Automation_37`, `Chrome Gomathy_72`, `Milind_62` ...
via `naukri_db.py` and `naukri_ai_gatekeeper.py`). No schedule of its own.

## Main files (`Configs/`)
| Path | What |
|---|---|
| `Configs/common_exclusions.db` | Symlink into `~/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/shared/CRM/Configs/`. Companies excluded, apply counts (about 190 KB, updated 24 Dec) |
| `Configs/naukri_config.json` | Symlink to `~/Downloads/Claudes/CRM/Configs/naukri_config.json` (Naukri search settings) |
| `Configs/naukri_credentials.json` | Naukri login. Secret, not shown. Excluded from the GitHub backup |
| `Configs/naukri_config.json.bak_20261220_cred` | Backup made when the credentials were split out |
| `Cleanup_Cache_Temp.command` | Standard cache cleanup |

## How to run
Nothing to run. Do not move the symlink targets.

## Pair on both disks
- `~/Downloads/Claudes/CRM` (MacBook) is the main CRM: country college / company databases, scrapers, launchers. See its README.
- This Seagate copy is the small Naukri-config part only. `naukri_config.json` here is a symlink to the MacBook file; the `naukri_config.json` listing here shows the same 728 bytes. `common_exclusions.db` has no copy in the MacBook CRM tree; it lives in the old Windows-era LinkedIn project folder.
