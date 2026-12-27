# CollegeFacebookPages (MacBook copy): empty skeleton; the code and data are on the Seagate disk
Finds the Facebook page of each Indian college by per-college web search (`Jobs/multi_search.py`). The college list is
read from `CRM/databases/colleges/india/faculty_emails.db`; results go to `data/college_facebook_pages.db`.
**This copy has no code and no data.** It holds only empty `config/`, `data/`, `logs/`, `output/` folders (created
2026-12-06 / 2026-10-11) and `Cleanup_Cache_Temp.command`. The working project is
`/Volumes/Seagate/Claudes/CollegeFacebookPages` (README there, scripts `find_college_facebook.py`,
`college_facebook_db.py`, `project_paths.py`, launcher `Run_Find_College_Facebook.command`, config
`config/search_config.json`, results DB `data/college_facebook_pages.db` ~8 MB, last written 2026-10-31).
Status: **data only / parked** (no scheduled job references it; the central README lists it as "data / older").
| File | What |
|---|---|
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
| `config/`, `data/`, `logs/`, `output/` | Empty |
How to run: do not run from here. Use the Seagate copy: `./Run_Find_College_Facebook.command` or
`python find_college_facebook.py --status` (Mac). The Seagate README still names this Downloads path as its working
directory; unclear whether `project_paths.py` there points at this folder.
