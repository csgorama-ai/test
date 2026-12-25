# Naukri_Scripts_70_71: Windows .bat suites that run the daily Naukri jobs (Windows-only, reference)

## What it does
Two Windows batch files that run the daily Naukri suites one launcher after another. Each writes a log, starts the project launchers in sequence, waits for each window to close, and emails a results table (S.No / Project / Result). Suite 70 covers the accounts except Gomathy and Amatullah. Suite 71 runs Gomathy and Amatullah on Chrome, retries failed or hung steps in Brave, and merges the Jain35 Naukri and Milind Firefox results from suite 70 into its email. Written 29 Nov 2026.

## Status
Windows-only, reference. Not used on the Mac. No LaunchAgent, `/Volumes/Seagate/Launchers/*.sh` or helper script references this folder. The Mac equivalents are the `scheduled_naukri*.sh` scripts in `/Volumes/Seagate/Launchers/` and the `.command` files in `/Volumes/Seagate/Launchers/` (for example `Naukri_Sandeep_Firefox_37.command`, `Naukri_Gomathy_Firefox_72.command`). The Naukri projects are `Naukri_Automation_37`, `Chrome Gomathy_72`, `Chrome Amatullah_73` and `Milind_62`.

## Main files
| Path | What it is |
|---|---|
| `Run_Daily_Suites_7_Minus_Gomathy_Amatullah_70.bat` | Suite 70, about 41 KB |
| `Run_Daily_Suites_Gomathy_Amatullah_Chrome_71.bat` | Suite 71, about 53 KB. Calls `register_runners.py` under `E:\Claudes\Mumbai_Colleges_RCS\Launchers\` |
| `Cleanup_Cache_Temp.command` | Cache cleanup (see `/Volumes/Seagate/Launchers/cleanup_caches.py`) |

Logs are written to a `logs` folder next to each .bat when run. The results email goes to a Gmail address named inside the .bat. No secrets were seen in the parts read, but the files were not read in full.

## How to run
Windows only: double-click a .bat (paths assume `E:\Claudes\...`). Do not run on the Mac.
