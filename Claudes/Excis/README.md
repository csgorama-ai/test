# Excis: comments on the Instagram posts of @excis_compliance
Likes and comments on the latest posts of @excis_compliance from the jain35 account, in Firefox. Run by hand, not
scheduled. DeepSeek writes the comment from the caption; for image-only posts DeepSeek vision reads the text on the picture.
Last updated: 2026-12-14.
## What it does
| Step | What the script does |
|---|---|
| Start | Instagram block guard, then Firefox on the jain35 profile through Marionette port 2831 |
| Pick posts | Loads the last 6 posts of the target (`recent_posts_window`), tries up to 3 (`max_post_attempts`) until `comments_per_run` comments are posted |
| Skip | Posts already commented (database), posts where comments are limited, unavailable profiles, sensitive captions |
| Context | Caption and the first comments; for image-only posts the picture is read by DeepSeek vision (OCR) |
| Like + comment | Likes first (`like_before_comment`), then writes a 15-80 word comment, pauses 60-150 s between posts |
| End | Records the post, emails the summary, closes its own Firefox |
## Files
| Path | What |
|---|---|
| `src/excis_suite.py` | the run: like, comment, post loop, main |
| `src/excis_config.py` | settings, paths, brand text ("Excis"), fallback comments, sensitive words, report email |
| `src/excis_prompts.py` | DeepSeek comment prompt and vision OCR |
| `src/excis_db.py` | SQLite table `excis_comments` (handle, post URL, comment, context, time) |
| `src/excis_utils.py` | Firefox start and Marionette attach, summary email |
| `config/run_settings.json` | `target_handle`, `target_url`, `comments_per_run` (1), `recent_posts_window` (6), `max_post_attempts` (3), `like_before_comment`, `follow_profile` (false), `last_run_date` |
| `data/excis_comments.db` | 14 comments, 2026-11-10 to 2026-11-21 |
| `launchers/00_FIRST_TIME_LOGIN_jain35.command` | open the jain35 profile once so Sandeep logs in by hand (no automation) |
| `launchers/01_Excis_Instagram_Comments_jain35_Firefox.command` | the run: lock, port check, `caffeinate`, `excis_suite.py` |
| `bin/Excis_Instagram_Comments_jain35_Firefox.bat` | Windows original |
| `logs_and_reports/` | `launcher_*.log` and `excis_comments_*.log` per run (empty now) |
Uses `shared/firefox_profile_jain35` (same profile as Instagram_Automation), `shared/ig_run.lock`, `shared/scripts/ig_human_pace.py`
and `ig_mac_firefox.py`, `keysai/deepseek_key.json` and `nvidia_keys/heyroute.json` (keys, not copied).
## Usage
```
cd /Volumes/Seagate/Claudes/Excis/launchers
zsh 00_FIRST_TIME_LOGIN_jain35.command             # once: log in by hand, then Cmd+Q
zsh 01_Excis_Instagram_Comments_jain35_Firefox.command
```
The script has no command-line options. Change the target or the number of comments in `config/run_settings.json`.
Exit codes: 0 ok, 1 error, 2 stopped by an Instagram block, 3 block cool-down still active.
Human speed (`~/Downloads/Claudes/AGENTS.md` section 3): 60-150 s between posts, 0.6-1.8 s before clicks.
## Schedule
None. Started by hand from jain35 (Firefox, Marionette port 2831).
## History
- 2026-11-10 to 2026-11-21: 14 comments recorded in the database (Windows runs; last run date 2026-11-21).
- 2026-12-09: ported to the Mac (Firefox, `ig_human_pace` pacing, 60-150 s between posts).
## Open
- No Mac run is recorded yet in `logs_and_reports/`.
- Part of Task 1 in `/Volumes/Seagate/TASKS.md` (all Instagram work on one Firefox switching accounts) only if Sandeep names it.
