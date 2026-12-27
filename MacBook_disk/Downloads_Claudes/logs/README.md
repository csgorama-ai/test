# logs: two old overnight run logs (data only)

## What it does
Holds two logs from an overnight batch run in September 2026. Each line is timestamped and records `START` and `DONE` for steps named "Gov enrich: <country>" (Australia, Austria, Belgium, Canada and so on), with a pending count and exit code. The first line shows the run settings (`max_hours=24.0`, skipped sets `india_faculty`, `uk`, `us`). It looks like a government-contacts enrichment job. The script that wrote them is not in this folder and was not found.

## Status
Data only, old. Nothing references this folder (no LaunchAgent, launcher or helper script). Last written 6 Sep 2026.

## Main files
| Path | What it is |
|---|---|
| `overnight/overnight_2026-09-05_23-13-12.log` | Main run, about 33 KB, 5 Sep 23:13 to 6 Sep 01:49 |
| `overnight/overnight_2026-09-06_03-18-08.log` | Short second run, about 0.7 KB |
| `Cleanup_Cache_Temp.command` | Cache cleanup (see `/Volumes/Seagate/Launchers/cleanup_caches.py`) |

## How to run
Nothing to run. Read the logs by hand. Safe to delete if no longer needed.
