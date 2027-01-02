# Instagram_College_Comments: PlacementHub comments on college posts
Comments on the latest Instagram post of Indian colleges to invite students to the PlacementHub Inter-College Business Case
Competition 2026. Two accounts take turns every morning: jain35 (Firefox) and internsafar2026 (Brave). The same code also runs
one-off event campaigns on request (for example Karwaan Jaipur). The DM campaign is stopped.
Last updated: 2026-12-14.
## What it does
| Part | What the script does | Status |
|---|---|---|
| Comments, PlacementHub competition | Takes the next college from `college_instagram_handles.csv` that has no comment yet, opens its latest post, likes it, writes an AI comment (DeepSeek, about the post) plus the fixed competition text, posts it | scheduled 05:20 |
| Same campaign, second account | internsafar2026 (Brave) continues after jain35 on the same campaign database, so no college is commented twice | scheduled 05:20, after jain35 |
| Event campaigns | One comment per college of one city: AI opening about the college's post + the fixed event block from an event file. Own campaign folder and database. Stops at the `stop_at` time. One Telegram message at the end | on request only |
| Delete a comment | Deletes our own comment on one post (the text must match) | by hand |
| DMs | 2-day cycle: day 1 appreciation DM, day 2 competition DM + poster, from internsafar2026 | STOPPED 2026-12-12 |
| Login tests | Open the browser, check the Instagram login, open our own profile. Never like or comment | by hand |
Colleges that block comments are skipped and the next college is taken. Instagram blocks stop the run (exit code 2) and the
45-minute cool-down is kept in `shared/ig_block_state.json`.
## Accounts (2026-12-14)
`config/instagram_accounts.json` (secrets: passwords; never share) lists every Instagram account: handle, password,
login email/phone, entity, campaigns, max comments per run (hard cap 30), enabled, saved in Firefox.
Accounts today: `jain35` (Firefox, profile `shared/firefox_profile_jain35`, Marionette 2831) and `internsafar2026`
(still Brave, `brave_profile_internsafar`); two new accounts to be added by Sandeep.
DROPPED 2026-12-14 (captcha on the new account; user). Former plan: ONE Firefox for all accounts, each logged in once and saved in Firefox,
switched with Instagram's own "Switch accounts"; strictly one after another; one Instagram schedule runs every
campaign and account in turn; internsafar moves from Brave to that Firefox.

## Files
| Path | What |
|---|---|
| `src/college_suite.py` | main comment suite (PlacementHub lane, jain35, Firefox). `--preview` shows the comments only, `--max N` caps this run |
| `src/college_suite_edge.py` | internsafar2026 default campaign (`config/run_settings_edge.json`, own college list) |
| `src/college_suite_edge_competition.py` | internsafar2026 on the PlacementHub competition campaign (shared campaign database) |
| `src/college_suite_event.py` | event lane: jain35, `config/run_settings_event.json` |
| `src/college_suite_karwaan.py` | the Karwaan Jaipur one-day campaign (12 Dec) |
| `src/run_event_campaign.py` | event runner: builds `campaigns/<id>/`, shows 2 sample comments, runs, restarts after a page error (up to 5 runs), sends Telegram |
| `src/delete_my_comment.py` | delete our own comment: `<post_url> <text in the comment>` |
| `src/college_suite_dm.py` | DM suite (stopped) |
| `src/college_prompts.py` | comment engine: styles, banned phrases, DeepSeek call, `event` mode |
| `src/college_config.py`, `college_db.py`, `college_utils.py` | settings and campaign loading, SQLite, browser and CSV helpers |
| `src/check_next_colleges.py` | offline check: which colleges count as done and which come next (no browser, no network) |
| `src/college_test_brave.py`, `college_test_edge.py` | login tests, never like or comment |
| `config/run_settings*.json` | which campaign folder each lane uses (`campaign_dir`), comments per run for the Internsafar default |
| `campaigns/placementhub_bcc_2026/` | the competition campaign: `campaign.json` (text, facts, fallbacks, poster, DM sequence), `data/college_comments.db`, `media/` (posters), logs |
| `campaigns/karwaan_jaipur_20261212/` | the Karwaan campaign: own `campaign.json`, database, Jaipur college list |
| `event_campaigns/EVENT_TEMPLATE.json` | copy this for a new event (city, state, comments, `stop_at`, event block, forbidden words, fallbacks) |
| `event_campaigns/karwaan_jaipur_20261212.json` | the worked example |
| `event_campaigns/wrong_handles.txt` | handles that are not a college (personal accounts); event campaigns never use them |
| `college_instagram_handles.csv` | 4,862 colleges with Instagram handle, state, district, match score (AISHE code) |
| `data/` | college list for the Internsafar default, `sent_links.jsonl` |
| `launchers/01_College_Comments_PlacementHub.command` | jain35, Firefox, port 2831 (profile `shared/firefox_profile_jain35`) |
| `launchers/02_College_Comments_Internsafar.command` | Internsafar default campaign, Brave, port 9227 |
| `launchers/03_College_Competition_Internsafar.command` | internsafar2026 on the competition campaign, Brave, port 9227 |
| `launchers/04_College_DM_Internsafar.command` | DMs (stopped) |
| `launchers/Run_Event_Campaign.command` | pick an event file, read the samples, type yes |
| `launchers/Run_Karwaan_Jaipur_Campaign.command`, `karwaan_telegram_when_done.py` | the one-day Karwaan runner and its Telegram message |
| `launchers/00_FIRST_TIME_LOGIN_*.command` | open a profile once so Sandeep logs in by hand (no automation) |
| `launchers/05_TEST_Login_PlacementHub.command`, `06_TEST_Login_Internsafar.command` | login tests |
| `bin/*.bat` | Windows originals of the launchers |
| `logs_and_reports/` | `launcher_*.log` per run and screenshots |
| `brave_profile_internsafar/`, `edge_profile_internsafar/` | browser profiles (large, not read) |
| `/Volumes/Seagate/Launchers/scheduled_instagram.sh` | scheduled run (see Schedule) |
| `~/Downloads/Claudes/helper_scripts/instagram_scheduled_daily0520.command` | opened by launchd in Terminal, runs `scheduled_instagram.sh 10 0`, closes its window |
| `~/Library/LaunchAgents/com.sandeep.instagram.college.daily0520.plist` | the 05:20 schedule |
| `~/Library/LaunchAgents/_disabled/com.sandeep.instagram.dm.daily2100.plist` | the stopped 21:00 DM schedule |
Uses `shared/scripts/ig_human_pace.py` (human pacing + block guard), `shared/scripts/ig_mac_firefox.py`, `shared/ig_run.lock`
(one Instagram run at a time), `nvidia_keys/` and `keysai/deepseek_key.json` (AI keys, not copied here).
## Usage
```
cd /Volumes/Seagate/Claudes/Instagram_College_Comments/launchers
zsh 01_College_Comments_PlacementHub.command --max 10        # jain35, up to 10 comments
zsh 03_College_Competition_Internsafar.command --max 10      # internsafar2026, up to 10 comments
zsh 01_College_Comments_PlacementHub.command --preview       # show the comments, post nothing
cd ../src
COLLEGE_BROWSER=brave python3 check_next_colleges.py         # offline: colleges done and next ones
COLLEGE_BROWSER=brave python3 delete_my_comment.py <post_url> "<text in our comment>"
cd ..
python3 src/run_event_campaign.py event_campaigns/<event>.json                 # 2 samples, asks, then runs
python3 src/run_event_campaign.py event_campaigns/<event>.json --preview-only
python3 src/run_event_campaign.py event_campaigns/<event>.json --yes           # no question
```
Exit codes of the launchers: 0 ok, 1 error, 2 stopped by an Instagram block, 3 block cool-down still active.
New event: copy `event_campaigns/EVENT_TEMPLATE.json`, edit it, then double-click `launchers/Run_Event_Campaign.command`.
Everything runs at human speed (`~/Downloads/Claudes/AGENTS.md` section 3): 60-150 s between comments.
While an event campaign runs, the scheduled job exits with "not run today: Instagram event campaign running".
## Schedule
- 05:20 daily (launchd `com.sandeep.instagram.college.daily0520`): `scheduled_instagram.sh 10 0` = up to 10 comments from
  jain35, 90 s pause, up to 10 from internsafar2026, no DMs. Hard stop 08:25. It waits for other automations first and
  skips (with a Telegram alert) if less than 1 hour is left. One Telegram message at the end with the counts.
- All GPT Guru runs (both accounts, @jain35 gets the first half of the time, @internsafar2026 the rest):
  00:50 (8 each, stop 03:05), 03:55 (14 each, stop 08:25), 09:12 (5, 10:00), 16:55 (5, 17:42),
  [27 Dec, user option C2: the 4 night runs merged into 2 longer ones, so @internsafar2026 gets 65-135 min per run;
  02:05 `daily1405` and 05:20 `daily0520` plists moved to `_disabled/`; 04:15 `daily1915` now runs 03:55]
  19:10 daily (5, 20:00; plist `instagram.college.daily2210`, moved 29 Dec from 22:10-23:40), 20:15 Mon-Sat (6, 21:25;
  plist `instagram.college.daily2005`). 22:00-23:00 stays free for the Campus Script (hotspot).
- Suneel Agarwal campaign: 21:45, 1 comment, stop 22:00 (@jain35 only).
- 1 Jan 2027 (user): no two schedules start less than 5 min apart - 20:05 -> 20:15 (college Mon-Sat + Sunday weekly),
  21:30 -> 21:45 (Suneel), 19:02 -> 18:50 (@suneelcoach), 12:00 -> 12:15 (@soul__n__souk). Old plists: ~/Library/LaunchAgents/_bak_20270101_times/.
- DM run at 21:00: stopped, plist in `~/Library/LaunchAgents/_disabled/`.
- Event campaigns: no schedule, started by hand.
## History
- 2026-12-09: Windows suites ported to the Mac (Firefox for jain35, Brave for Internsafar), human-speed pacing, campaign
  folder `placementhub_bcc_2026`, never comment twice on a college (go strictly by the database).
- 2026-12-10: Internsafar moved from Edge to Brave; 2-day DM cycle; two launchd runs (05:20 comments, 21:00 DMs).
- 2026-12-12: Karwaan Jaipur event campaign (jain35, Jaipur colleges, fixed event text). It ended with 18 comments, 4 of them
  deleted again with `delete_my_comment.py`. The generic runner `run_event_campaign.py`, the template, `wrong_handles.txt` and the
  `event` mode in `college_prompts.py` came from it. Scheduled jobs do not run while an event campaign runs.
- 2026-12-12: DM campaign stopped (most college accounts do not approve message requests); 21:00 plist moved to `_disabled`.
- 2026-12-13: 05:20 run: jain35 step failed in 20 s (geckodriver exited, "Could not launch or connect Firefox"), internsafar2026 posted 10.
- 2026-12-15: 05:20 run: jain35 failed again ("Port 2831 is closed"), internsafar2026 posted 10. Cause: Firefox updated
  itself to 162 on 14 Dec 18:52; the first start of the jain35 profile on the new version restarts Firefox once, and the
  port was checked only once, during that restart. Fix in `shared/scripts/ig_mac_firefox.py` (`_stable`): the port must
  still answer 10 s after start, otherwise wait up to 60 s for Firefox's own restart, otherwise launch once more.
  Tested 15:31 (blank page, no Instagram): launch + attach OK on 162.
- 2026-12-15: alerts reworded (user): no "IG" / "DMs"; each alert names the account (@jain35 Firefox /
  @internsafar2026 Brave) and the campaign; the 05:20 summary lists comments per account with each account's result.
  One-time 22:15 run for @jain35: 10 comments posted (23:25).
- 2026-12-16: more comments (user asked 20 per account): a second daily run at 22:30, 6 per account, hard stop
  00:10 (launchd `com.sandeep.instagram.college.daily2230`, first run 17 Dec) -> up to 16 per account a day. 20 does
  not fit: 10 per account takes ~150 min, the free evening slot (after the 22:15 tweets, before 00:15 Naukri) is ~100 min.
  @internsafar2026 Brave profile moved to `~/Downloads/Claudes/Instagram_Internsafar/brave_profile` (crashes on Seagate).
## Open
- Task 1 in `/Volumes/Seagate/TASKS.md`: all campaigns on one Firefox switching Instagram accounts, in sequence, max 30
  comments per account per run, one Instagram schedule. Waiting for Sandeep: the list of accounts and each one's campaign.
- 13 Dec jain35 failure (geckodriver exit -9): a retry after 10 s is in `attach()`; root cause not confirmed (the
  15 Dec failure was a Firefox update restart, fixed).
- The `00_FIRST_TIME_LOGIN_PlacementHub` and `05_TEST_Login_PlacementHub` launchers use `firefox_profile_placementhub`
  (port 2832), but the runs use `shared/firefox_profile_jain35` (port 2831). The login is not shared between them.
- `college_suite_dm.py` still sets browser `avast` (Windows name); DMs are stopped, so not fixed.

## Browser drivers are stopped after each step (2026-12-26)
`Launchers/scheduled_instagram.sh` now stops the browser drivers each step started (geckodriver for @jain35 / Firefox,
chromedriver for @internsafar2026 / Brave) when the step ends or hits its hard stop (`stop_new_drivers`). Before this,
every run left its drivers running (26 Dec: 4 geckodrivers + 2 chromedrivers). Drivers of other projects are left alone.
Also 26 Dec: macOS refused to start the installed geckodriver ("Security policy would not allow process"); a fresh
copy of the same Mozilla release (v0.37.1) fixed it - old file kept as `~/.wdm/geckodriver.blocked_20261226`.

## Suneel Agarwal campaign (user 2026-12-26)
Promotes Suneel Agarwal's communication-skills work instead of PlacementHub / InternSafar. **@jain35 only, ONE comment per
post**, daily **21:30**, **1 comment a day** (user 27 Dec; was 8), stop 22:00.
- Campaign: `campaigns/suneel_agarwal_2027/campaign.json` (own database `data/college_comments.db`: every college gets it
  once; colleges already commented for GPT Guru may get it too - user OK). Mode `event`: DeepSeek writes 1-2 sentences
  about the post + a bridge line (it may not name the skill, Suneel or LinkedIn), then the fixed text = Sandeep's draft +
  "Suneel Agarwal on LinkedIn - linkedin.com/in/suneelagarwal" + "WhatsApp: +91 98210 37546".
- Instagram handle: to be added later by Sandeep (line "Instagram: @<handle>" under the WhatsApp line).
- Run chain: launchd `com.sandeep.instagram.suneel.daily2030` -> `helper_scripts/instagram_suneel_daily2030.command`
  -> `IG_CAMPAIGN=suneel Launchers/scheduled_instagram.sh 1 0 22:00` -> `launchers/05_College_Comments_Suneel_jain35.command`
  -> `src/college_suite_suneel.py` (settings `config/run_settings_suneel.json`).
- Preview one comment without posting: `cd src && python3 _preview_suneel.py`.
- 2026-12-26 also fixed: the wrapper counted comments in the old placementhub_bcc_2026 database, so the GPT Guru
  Telegram summaries showed 0; it now reads campaigns/gpt_guru_2027.
- 2026-12-26: `event_prompt` may set `bridge` (own bridge-sentence instruction) and `extra_rules` (added to the AI rules).
  Used by the Suneel campaign (visitor voice, nothing is "hosted", no event). Campaigns without them work as before.
- 2026-12-26 (user): the Suneel campaign's Telegram message also lists the posts commented in that run
  ("Posts commented: - <college>: <post link>"). Only this campaign; GPT Guru messages stay status-only.
- 2026-12-26 (user): after posting, `find_my_comment_url()` reads the direct link of OUR comment (its timestamp link,
  `.../p|reel/<code>/c/<id>/`) and stores it in `college_comments.comment_url` (`record_comment_url()`, column added
  automatically). The Suneel Telegram lists that comment link (the post link only if Instagram did not show it).
- 2026-12-27 (user): each GPT Guru run splits its time - @jain35 gets the FIRST HALF of the window (then it is stopped,
  a normal end), @internsafar2026 the rest after the 90 s pause. Before, @jain35 used nearly all of it and
  @internsafar2026 was skipped in 3 of 4 runs (27 Dec: 26 vs 1 comments). `Launchers/scheduled_instagram.sh` (`half_at`).

## Suneel campaign: serious posts only (user 2026-12-27)
The 27 Dec Suneel comment (with @suneelcoach) went on a 2023 meme reel of @kdc_efx ("When 1st years girls come to
clg 😂😂 wait till end"). Campaigns with `"serious_posts_only": true` in campaign.json (now `suneel_agarwal_2027`)
check every post before commenting (`is_serious_post()` in `src/college_prompts.py`):
1. no caption text -> skipped (cannot be judged);
2. word check: laughing emojis, meme / funny / prank / troll, "wait till end", "when 1st years", clg, crush ... -> skipped;
3. DeepSeek decides SERIOUS (academics, placements, seminars, achievements, formal events and greetings) or NOT
   (memes, fun reels, gossip, personal, tragedy). An AI error counts as NOT.
A skipped post logs "🚫 Not a serious post" and the next post of the college is tried (at most 3 per college).
The GPT Guru campaign is not changed (flag not set). Tested 27 Dec on 7 sample captions: all as expected.

## Blocked handles: student-run accounts (user 2026-12-27)
`data/blocked_handles.txt` lists handles that are never commented on (or DMed) again, in **every** campaign
(GPT Guru, Suneel, any new one): accounts that look run by students (memes, fun reels) rather than a proper social
media team. `load_colleges()` (`src/college_utils.py`) drops them when the list is read ("blocked (student-run)" in the log).
- By hand: add one handle per line (`#` starts a note).
- Automatic: when the serious-post check (Suneel campaign) finds a meme / fun / casual post, the handle is added
  (`block_handle()`, log line "⛔ ... added to the blocked handles") and no other post of it is tried. Not blocked for:
  no caption, condolence / tragedy, AI error.
- First entry: `kdc_efx` (Kuppam Degree College, the 27 Dec meme reel).

## Restart after a lost browser connection (user 2026-12-29)
29 Dec 02:09: Selenium lost the Brave browser while @internsafar2026 typed its first comment; the step ended and 55 min
were unused, and the summary said "0 comments - OK". Now `Launchers/scheduled_instagram.sh` (`step()`) reads what the
step wrote: an error -> the account's status is FAILED; a lost connection ("invalid session id", "browser has closed
the connection", "no such window" ...) -> the browser is closed and the step starts again after 30-60 s, at most 2
restarts and only with at least 10 min left before the step's end. Works for both accounts. Sandeep chose this over
moving @internsafar2026 to Firefox (no new sign-in wanted). Backup `scheduled_instagram.sh.bak_20261229_restart`.

## Sundays: no GPT Guru comments from @jain35 (user 2026-12-30)
Sunday is the day of the weekly comments (~12 accounts, `Instagram_Designer_Comments/comment_weekly.py`, 20:05, from
@jain35). On Sundays every GPT Guru run skips the @jain35 step; @internsafar2026 gets the whole run time.
Telegram: "@jain35: 0 comments - not run (Sunday: weekly comments day)". In `Launchers/scheduled_instagram.sh`;
`GPT_GURU_JAIN35_SUNDAY=1` turns it off for one run. Not affected: the Suneel campaign (21:30), @suneelcoach and
@soul__n__souk comments. Backup `scheduled_instagram.sh.bak_20261230_sunday`.

## The college's own handle is tagged too (user 2026-12-30)
GPT Guru (`gpt_guru_2027`) and Bizathon (`placementhub_bcc_2026`) comments also tag the college whose post gets the
comment: campaign.json `"tag_college_handle": true`; `src/college_suite.py` adds `@<handle>` right after the existing
`@placementhubofficial` (GPT Guru), or as a new last line (Bizathon has no tag yet). The Suneel campaign is unchanged.
Not affected: weekly comments, @suneelcoach, @soul__n__souk (Instagram_Designer_Comments). Backups `*.bak_20261230_tag`.
