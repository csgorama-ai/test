# GovtEduSkillHandles (MacBook copy): empty skeleton; the code and data are on the Seagate disk
Searches for X (Twitter) accounts of Indian government education and skill bodies and officers (`Jobs/multi_search.py`),
then fetches public profile metadata. Queries are in `config/search_config.json`; results go to
`data/govt_edu_handles.db`; CSV exports go to `output/`.
**This copy has no code and no data.** It holds only empty `backups/`, `config/`, `data/`, `logs/`, `output/` folders
(created 2026-12-06) and `Cleanup_Cache_Temp.command`. The working project is
`/Volumes/Seagate/Claudes/GovtEduSkillHandles` (README there; scripts `find_govt_x_handles.py`, `handles_db.py`,
`x_profile.py`, `project_paths.py`; launcher `Run_Find_Govt_X_Handles.command`; results DB ~7.6 MB, last written
2026-10-16; export `output/govt_x_handles_2026-10-11.csv`).
Status: **data only / parked** (no scheduled job references it).
| File | What |
|---|---|
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
| `backups/`, `config/`, `data/`, `logs/`, `output/` | Empty |
How to run: do not run from here. Use the Seagate copy: `./Run_Find_Govt_X_Handles.command`, or
`python find_govt_x_handles.py --status` / `--export output/govt_x_handles.csv` (Mac). Resume-safe; do not run alongside
another heavy `multi_search` job.
