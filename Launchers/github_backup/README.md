# GitHub backup of the Seagate disk

Backs up **everything on the Seagate disk** to the public repository
**https://github.com/csgorama-ai/test**, except keys, passwords, credentials and logged-in browser profiles.

**Daily 11:00** (launchd `com.sandeep.github.backup.daily1100` -> Terminal -> `~/Downloads/Claudes/helper_scripts/github_backup_daily1100.command`).
Any time by hand: double-click `Backup_Seagate_to_GitHub.command`. Each run uploads only what changed since the last one.
Telegram only on failure or when a script with a key inside is found. Skipped if the Seagate disk is not mounted.

## Where things are
| What | Where |
|---|---|
| Git repository | `/Volumes/Seagate` itself (`.git` at `/Volumes/Seagate/.git`); one folder per project, as on the disk |
| What is left out | `/Volumes/Seagate/.gitignore`, the only rules used (the projects' own `.gitignore` files are not used) |
| Script | `backup_seagate_to_github.py` (`--check` = stage and scan only, no upload) |
| Logs | `logs/backup_<time>.log`, `logs/gitleaks_last.json` |
| GitHub login | `gh` as **csgorama-ai** (approved in the CSG-MM Chrome profile, 20 Dec 2026); it renews itself, with about 6 months before a new login is needed |

## Rules for keys and passwords
- Never put a key or password inside a script. Keep it in a separate file that `.gitignore` leaves out:
  `keysai/`, `nvidia_keys/`, `keys.json`, `*credential*`, `.env`, `email_config*.json`, `email1001.json`,
  `naukri_credentials.json`.
- Naukri passwords: `naukri_credentials.json` next to each `naukri_config.json` (`CRM/Configs` for Sandeep,
  Gomathy, Amatullah, Milind). The scripts merge it in when they load the config.
- Before each upload, gitleaks checks every file. A file it flags is not uploaded: it is added to the "flagged"
  section of `.gitignore`, and a Telegram message names any script that has a key inside.

## What else is left out
Browser profiles (`*profile*/`, `user_data*/`), saved web pages from logged-in sessions (`page_at_stop.html`,
`debug_*.html`, saved Google pages), files over 95 MB, caches / `__pycache__` / `venv`, macOS `._` files, and the
old per-project Git history (`.git_local_history/`, renamed from `.git` on 20 Dec 2026; rename it back to use it).

## Limits
GitHub allows 100 MB per file and 2 GB per push. The script commits per project (sub-folders for projects over
600 MB) and pushes in parts of about 0.9 GB.

## History
- 2026-12-20: first backup, 16,308 files (about 3.1 GB) in 275 commits and 4 pushes. Naukri passwords moved
  out of `naukri_config.json` and one test script.

## MacBook disk is backed up too (user 2026-12-26)
Before each backup, `mirror_macbook.sh` copies `~/Downloads/Claudes` -> `/Volumes/Seagate/MacBook_disk/Downloads_Claudes`
and `~/Library/LaunchAgents` -> `/Volumes/Seagate/MacBook_disk/LaunchAgents` (rsync, one-way, deletions mirrored).
Left out already at the copy: browser profiles / sessions, key / token / chat-id / password / credential files, .env,
key4.db / cookies, venvs, caches, `._` files, files over 95 MB, names exFAT cannot store. `.gitignore` and the
gitleaks scan then apply as for every other folder. Called by `helper_scripts/github_backup_daily1100.command`.
