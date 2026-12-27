# Deploy: packaged Windows "OfficePunch" attendance app (binary + DB), no source
A deployment bundle from 2026-07-31 (31 MB): `Deploy/OfficePunch.exe` (a Windows executable, apparently an office
punch-in / attendance tracker) and its `data/` folder with `attendance.db` and `machine.lock`. There is no source code,
no docs and no launcher in the folder, so what the app does is inferred from its names only. It was not run or opened.
Status: **archived / unclear**. Nothing in launchd, `Launchers` or `helper_scripts` references it; it is not in the
central `/Volumes/Seagate/Claudes/README.md`. It only appears in `README/databases_master_list.md` as a database entry.
| File | What |
|---|---|
| `Deploy/OfficePunch.exe` | Windows executable (32 MB). Cannot run natively on macOS |
| `Deploy/data/attendance.db` | SQLite DB (20 KB, 2026-07-31); contents not inspected |
| `Deploy/data/machine.lock` | Small lock file (406 bytes), probably ties the app to one machine |
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
How to run: Windows only (double-click `OfficePunch.exe`); not usable on this Mac. Unclear: who uses it, where the
source lives, and whether the DB holds real attendance records (check before deleting).
