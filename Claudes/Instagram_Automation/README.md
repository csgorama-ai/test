# Instagram_Automation: like and comment on a fixed list of profiles
Likes and comments on the latest posts of 13 Instagram profiles from the jain35 account, in Firefox. Run by hand, not
scheduled. The comment is an AI line about the post (HeyRoute / NVIDIA key pool); the post is never commented twice.
Last updated: 2026-12-14.
## What it does
| Step | What the script does |
|---|---|
| Start | Checks the Instagram block guard (a recent block in any lane keeps the run stopped for 45 minutes), then opens Firefox on the jain35 profile through Marionette port 2831 |
| Each profile | Opens the profile, loads recent posts, tries up to 4 posts (`IG_MAX_POST_ATTEMPTS`), skips posts already liked or already commented by jain35 |
| Like | Clicks the heart in the page (DOM). The picture-matching click is Windows only |
| Comment | Writes an AI comment about the caption; falls back to the configured `IG_COMMENT_TEXT` |
| Record | Saves the post URL in `data/instagram_comments.db` so it is never commented again |
| End | Stops after `IG_TARGET_LIKES_PER_RUN` (10) likes, emails the summary (Brevo), sends a notification, closes its own Firefox |
## Files
| Path | What |
|---|---|
| `src/Zinstagram_suite.py` | the run: AI comment, like, comment, main loop |
| `src/Zinstagram_config.py` | settings: `IG_MY_USERNAME`, `IG_TARGET_PROFILES` (13 profile URLs), likes per run, port 2831, profile path, report email |
| `src/Zinstagram_utils.py` | Firefox start and Marionette attach, window helpers, summary email |
| `src/instagram_db.py` | SQLite table `instagram_comments` (handle, post URL, emoji, comment, time) |
| `data/instagram_comments.db` | created on the first run (the folder is empty now) |
| `Images/heart_empty.png` | picture for the Windows like click |
| `launchers/00_FIRST_TIME_LOGIN_jain35.command` | open the jain35 profile once so Sandeep logs in by hand (no automation) |
| `launchers/01_Instagram_LikeAndComment_jain35_Firefox.command` | the run: lock, port check, `caffeinate`, `Zinstagram_suite.py`, closes Firefox |
| `bin/*.bat` | Windows originals |
| `logs_and_reports/` | `launcher_instagram_suite_*.log` and `instagram_suite_*.log` per run (empty now) |
Uses `shared/firefox_profile_jain35` (same profile as Excis, so one login serves both), `shared/ig_run.lock` (one Instagram
run at a time), `shared/scripts/ig_human_pace.py` and `ig_mac_firefox.py`, `nvidia_keys/heyroute.json` (key, not copied).
## Usage
```
cd /Volumes/Seagate/Claudes/Instagram_Automation/launchers
zsh 00_FIRST_TIME_LOGIN_jain35.command            # once: log in by hand, then Cmd+Q
zsh 01_Instagram_LikeAndComment_jain35_Firefox.command
```
The script has no command-line options of its own. The launcher passes extra arguments on, but nothing reads them.
Change the profile list or the likes per run in `src/Zinstagram_config.py`.
Exit codes: 0 ok, 1 error, 2 stopped by an Instagram block, 3 block cool-down still active.
Human speed (`~/Downloads/Claudes/AGENTS.md` section 3): waits of 0.6-1.8 s before clicks and 6-15 s between page loads,
enforced by `ig_human_pace.py`. Keep sign-ins to at most 4 per hour.
## Schedule
None. Started by hand from jain35 (Firefox, Marionette port 2831). No launchd plist and no `Launchers/` script for it.
## History
- 2026-12-09: ported from Windows to the Mac (Firefox, DOM like button, `ig_human_pace` pacing, lock file).
- Waiting for manual logins after the port (Launchers/status_note.txt, "Instagram ported (3 projects)").
## Open
- No run is recorded yet in `logs_and_reports/` or `data/`.
- Part of Task 1 in `/Volumes/Seagate/TASKS.md` (all Instagram work on one Firefox switching accounts) only if Sandeep names it.
- The 13 target profiles are in the code. Moving them to a JSON file under `config/` is not done.
