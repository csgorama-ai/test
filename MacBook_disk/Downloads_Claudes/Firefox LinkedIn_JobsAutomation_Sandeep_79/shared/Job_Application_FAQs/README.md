# Job_Application_FAQs: CV document and Gmail login file for the emailers (data only, secrets)

## What it does
Shared support data for the job emailers: Sandeep's profile/CV Word document and a small JSON file with the Gmail login the emailers use to send mail. The folder `/Volumes/Seagate/Claudes/Job_Application_FAQs` is a symlink to this location (`/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/shared/Job_Application_FAQs`), so this README appears under both paths.

## Status
Data only, no code. Used by other projects at run time. No LaunchAgent or launcher references the folder name directly.

## Main files
| Path | What it is |
|---|---|
| `email_config729.json` | Gmail SMTP login (address and app password), not shown. Keep out of git and READMEs |
| `Profile Sandeep Sep26.docx` | CV / profile document (about 285 KB, dated Nov 2026) used as the base for tailored CVs |
| `Cleanup_Cache_Temp.command` | Cache cleanup (see `/Volumes/Seagate/Launchers/cleanup_caches.py`) |

## How to run
Nothing to run. Do not copy the config file anywhere that is synced or published.
