# CRM (MacBook): company and college databases, scrapers and country configs

The contact database behind the email campaigns. It holds SQLite databases of colleges and companies per country, the scrapers that
fill them (website email crawls, faculty / AISHE imports, NASSCOM, Wellfound), and the Naukri and country configs. The email
campaigns in `~/Downloads/Claudes/elasticmail` read from here; Naukri scripts read `Configs/`.

## Status
**By hand / data.** No launchd job runs it (grep of LaunchAgents, `/Volumes/Seagate/Launchers`: no match). Scrapers are started from `Launchers/*.sh`.
The college DB is live data: `databases/colleges/india/faculty_emails.db` (254 MB, modified 24 Dec) is used by
`elasticmail/India/colleges` (campaign scripts such as `export_student_body_csv.py`, `import_campaign5_csv_to_db.py`).

## Main files
| Path | What |
|---|---|
| `databases/colleges/india/faculty_emails.db` | India college + faculty emails (main inventory, AISHE import). Used by elasticmail/India/colleges |
| `databases/colleges/india/colleges_instagram.db` | College Instagram handles |
| `databases/colleges/<country>/` | Bangladesh, Indonesia, Nepal, Pakistan, Sri Lanka college DBs (Oct 2026) |
| `databases/companies/<country>/` | India (companies_india, NASSCOM, Wellfound), Bangladesh, Pakistan, Indonesia company DBs (Aug-Sep 2026) |
| `Colleges/`, `Companies/` | Scraper code per country (`India/FacultyScraper`, `NasscomScraper`, `enrich_emails_*.py`), each with its own README |
| `Colleges/India/faculty_emails.db` | Old 61 KB leftover (Aug 2026); NOT the live DB, the live one is under `databases/` |
| `Launchers/` | 10 groups of `.sh` / `.bat` scrapers (India, Gulf, Pakistan, Bangladesh, Indonesia, USA staffing) plus a status dashboard |
| `Configs/` | `config_<country>.json`, `naukri_config.json`, `naukri_faq.json`, `naukrigulf_config.json` |
| `python_scripts/` | About 48 one-off helpers (create launchers, schema checks, email intelligence) |
| `Dashboard/`, `Messaging/` | Dashboard launcher; LinkedIn message template and export sample |

## How to run
Mac: `Launchers/00_View_Global_Scraper_Status_Dashboard.sh` for status; per-country scrapers in `Launchers/01_...` to `10_...` (`.sh` on Mac, `.bat` on Windows).
Details for sends: `elasticmail/README_FOLDERS.txt`. Master DB list: `~/Downloads/Claudes/README/databases_master_list.md`.

## Pair on both disks
- This folder is the main CRM and the live one for databases and scrapers.
- `/Volumes/Seagate/Claudes/CRM` holds only `Configs/` for the Naukri scripts: `naukri_config.json` is a symlink to `Configs/naukri_config.json` here, `naukri_credentials.json` (secret) and `common_exclusions.db` (symlink to the old Windows-era LinkedIn project) sit only on the Seagate side.
