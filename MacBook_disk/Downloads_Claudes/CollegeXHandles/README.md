# CollegeXHandles (MacBook copy): empty skeleton; the code and data are on the Seagate disk
Finds the X (Twitter) handle of each Indian college by per-college web search (`Jobs/multi_search.py`). The college
list is read from `CRM/databases/colleges/india/faculty_emails.db`; results go to `data/college_x_handles.db`.
**This copy has no code and no data.** It holds only empty `config/`, `data/`, `logs/`, `output/` folders (created
2026-12-06 / 2026-10-11) and `Cleanup_Cache_Temp.command`. The working project is
`/Volumes/Seagate/Claudes/CollegeXHandles` (README there, scripts `find_college_x.py`, `college_x_db.py`,
`project_paths.py`, launcher `Run_Find_College_X.command`, config `config/search_config.json`, results DB
`data/college_x_handles.db` ~8 MB, last written 2026-10-13).
Status: **data only / parked** (no scheduled job references it). The handles are used as targets by
`Twitter_Campaigns` per the central README; how the list is handed over is unclear.
| File | What |
|---|---|
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
| `config/`, `data/`, `logs/`, `output/` | Empty |
How to run: do not run from here. Use the Seagate copy: `./Run_Find_College_X.command` or
`python find_college_x.py --status` (Mac). Resume-safe queue; do not run alongside another heavy `multi_search` job.
