# LinkedIn_Hiring_Post_Emailer: generated CVs only (output folder, data only)

## What it does
Holds CVs generated for specific job posts by the hiring emailer, named `Sandeep Jain <job title> <location>` and saved as `.docx`, `.pdf` and `.json` (the tailored CV content). The code that once lived here was moved to `/Volumes/Seagate/Claudes/_archived_hiring_emailers`. The live emailer is `/Volumes/Seagate/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68`.

## Status
Data only. No LaunchAgent, `/Volumes/Seagate/Launchers/*.sh` or helper script references this folder by name. Whether the live emailer still writes here is unclear (latest files are from 11 Dec 2026).

## Main files
| Path | What it is |
|---|---|
| `generated_cvs/*.docx` | Tailored CV, Word format |
| `generated_cvs/*.pdf` | Same CV as PDF |
| `generated_cvs/*.json` | Structured content the CV was built from |
| `generated_cvs/..._2.*` | Second CV for the same title and place |
| `Cleanup_Cache_Temp.command` | Cache cleanup (see `/Volumes/Seagate/Launchers/cleanup_caches.py`) |

About 55 files in total. No scripts and no configs.

## How to run
Nothing to run. Open the files by hand.
