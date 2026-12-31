# MacBook transfer — Twitter_Campaigns (InternSafar)

Zip **this folder only** and copy it to the Mac. External Windows deps were vendored under `shared/` so you do not need the rest of `E:\Claudes`.

Scripts are still Windows-oriented. This README is the porting checklist — nothing was rewritten for macOS yet.

## What this project is

Posts **InternSafar** tweets on X/Twitter (Firefox + Marionette).

| Campaign file | Purpose | Active |
|---------------|---------|--------|
| `campaigns/internsafar_cascade_to_colleges.json` | Tag govt/org handles; ask them to cascade to colleges | yes |
| `campaigns/internsafar_colleges.json` | Tag college handles directly | yes |
| `campaigns/internsafar_merchandiser_navi_mumbai.json` | Older Merchandiser Intern (Navi Mumbai) angle | no |

Windows cycle launchers (replace with shell scripts on Mac):

- Cascade: `Batch_Runners/05_Campaign-2-NonMah_POST_2_TWEETS_16.bat` → `run_other_states_campaign.py --campaign internsafar_cascade_to_colleges`
- Colleges: `twitter_colleges/08_Campaign-3-Colleges_POST_10_TWEETS_46.bat`

## What to zip / bring to the Mac

| Include | Why |
|---------|-----|
| `Python_Scripts/`, `campaigns/`, `handles/`, `config.json` | Core runner |
| `Database/campaigns.db` | Already-tagged handle progress |
| `shared/ntfy_notifier.py` | Progress push notifications |
| `shared/keysai/` | DeepSeek key (gitignored — must be on disk when zipping) |
| `shared/nvidia_keys/` | NVIDIA + HeyRoute keys (gitignored — must be on disk when zipping) |
| `shared/Brevo/.../mail_config.json` | Present for completeness (gitignored secrets; current email reporter is a no-op) |
| `Batch_Runners/`, `twitter_colleges/` | Reference for rewriting launchers |

Not required on Mac: sibling `E:\Claudes\*` folders, empty `logs/screenshots/`, root duplicate CSVs.

Inventory of `shared/`: see `shared/README_FOR_MAC.md`.

## Retarget these paths on Mac

| Windows path still in code/config | Use instead |
|-----------------------------------|-------------|
| `E:\Claudes\nvidia_keys` | `shared/nvidia_keys` |
| `E:\Claudes\nvidia_keys\heyroute.json` | `shared/nvidia_keys/heyroute.json` |
| `E:\Claudes\keysai\deepseek_key.json` | `shared/keysai/deepseek_key.json` |
| `E:\Claudes` on `sys.path` for `ntfy_notifier` | Put `shared/` on `sys.path` (or import that file) |
| `E:\Claudes\Brevo\Brevo\quizsandeep@gmail.com\mail_config.json` | `shared/Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` |
| `E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py` | Optional; only for Windows daily-suite registration |
| Desktop Firefox `.lnk`, `taskkill`, PowerShell clipboard, `winsound` | macOS Firefox + `pbcopy` / process kill / beep equivalents |
| `Batch_Runners/*.bat`, `twitter_colleges/*.bat` | `.command` / shell scripts |

Marionette port: **2828** (`config.json` → `firefox_marionette_port`).

## Suggested Mac port order

1. Point `config.json` key paths at `shared/nvidia_keys` and `shared/keysai/...`.
2. Point ntfy import at `shared/ntfy_notifier.py` (remove hardcoded `E:\Claudes`).
3. Port `Python_Scripts/x_poster.py` (Firefox launch/attach, clipboard, beep, kill).
4. Neutralize Windows-only `ctypes.windll` console tweak in `run_other_states_campaign.py`.
5. Replace `.bat` runners with shell scripts.
6. Smoke-test: `python run_campaign_tweet.py --dry-run`, then one real post with Firefox already logged into X.

## Python modules used (expect on Mac)

- `selenium`, Firefox geckodriver / webdriver-manager
- `openai` (NVIDIA NIM / HeyRoute / DeepSeek clients)
- stdlib only for `ntfy_notifier.py`

## Notes

- Progress notifications go to ntfy topic **Internsafar_Progress** (not Gmail). `report_email.py` is intentionally a no-op.
- Screenshots under `logs/screenshots/` were cleared on Windows before transfer (~734 MB removed). New runs may recreate that folder.

## Daily MSEDCL complaint tweet - @AppKiAawaz on Brave (2026-12-15)
User request: one tweet a day to @MSEDCL complaining that Maharashtra's power rates are the highest in India compared
with any other state; new wording every day.
- Script: `Python_Scripts/post_msedcl_complaint.py` (`--dry-run` = wording only, `--force` = post again today).
- Account: @AppKiAawaz, in the bot's OWN Brave profile `~/Downloads/Claudes/Twitter_AppKiAawaz/brave_profile`
  (internal disk: on the Seagate disk Brave froze; old copy `brave_profile_appkiaawaz/`) (remote debugging port 9230; the
  personal Brave is never used). First time: double-click `Batch_Runners/08_FIRST_TIME_LOGIN_AppKiAawaz_Brave.command`
  and log in by hand once. Before posting, the script checks the logged-in account is @AppKiAawaz, else it stops.
- Wording: NVIDIA keys from `config.json` `nvidia_keys_dir` picked at random, one failed key -> wait 20-45 s -> the
  next, at most 5 keys; then DeepSeek with the date added at the end; then a fixed draft with the date. Each draft:
  starts with @MSEDCL, <= 270 characters, English, at most 2 hashtags, no invented figures, not too close to the last 30
  tweets, no season that does not match today (the date and season are in the prompt; summer / monsoon / winter
  angles only in their months); a long draft is shortened at a hashtag / sentence / word. Model: `google/gemma-3-12b-it` (the project's `meta/llama-3.2-11b-vision-instruct` is end-of-life, HTTP 410).
- Posting: X's composer is now a plain textarea ("What's happening?" on x.com/home), so the script has its own steps:
  empty the box (X can keep an unsent draft), type key by key, check the box holds exactly the tweet, pause, Post,
  confirm the box cleared. Screenshots in
  `logs/screenshots/msedcl_*`. History: `Database/msedcl_complaints.db` (table `tweets`); one posted tweet per day.
- Schedule: launchd `com.sandeep.twitter.msedcl.daily2215` -> `/Volumes/Seagate/Launchers/scheduled_msedcl_tweet.sh`,
  daily 22:15, first run 16 Dec 2026; log `Launchers/logs/scheduled_msedcl_tweet.log`.
- 2026-12-15 test: wording OK (DeepSeek + date, because the NVIDIA keys failed: 403 "Authorization failed" / 404
  "not found for account" with every live model - the keys list models but cannot call them, most likely credits used
  up). Not posted: the bot's Brave profile is not logged in to X yet (copying the X cookies from the personal Brave did
  not carry the login). Waiting for Sandeep's one-time login.
- 2026-12-15 17:45: test tweet POSTED (DeepSeek wording; it said "Summer has arrived" - Sandeep corrects it by hand;
  season rules added). 17:49: second test stopped by the safety check (the box still held the first draft's text, 121/270
  chars) - nothing posted; box clearing and hashtag-safe shortening fixed. Daily schedule from 16 Dec 22:15.

## Second daily complaint: PMC, Hadapsar railway station roads (2026-12-16)
Same script and account (`post_msedcl_complaint.py`, @AppKiAawaz, Brave), topic `pmc` in `TOPICS`.
- To: @PMCPune @CPPuneCity. Complaint: road and traffic conditions outside Hadapsar railway station are very bad; the
  road chokes whenever a train arrives or a heavy truck passes; many complaints, not attended to. Hashtags (2-3) from
  #Pune #Hadapsar #PuneTraffic #HadapsarStation #PMC #RoadSafety.
- Wording: DeepSeek only, a new draft every day from rotating angles (train arrivals, heavy trucks, parking, senior
  citizens, missed trains, ambulances, unattended complaints, requests for traffic police / pick-up zone / truck limits);
  the date is ALWAYS added at the end. Checked: both handles present, <= 270 characters, at most 3 hashtags, not too
  close to the last 30 PMC tweets. DeepSeek down -> a fixed draft + date.
- Order: the 22:15 run posts MSEDCL, waits 60-150 s, then PMC (`--topic all`, the default). One posted tweet per topic
  per day (table `tweets`, column `topic`). By hand: `--topic pmc`, `--topic msedcl`, `--dry-run`, `--force`.
- 2026-12-16: first PMC tweet posted by a one-time waiter (`Launchers/oneoff_pmc_tweet_20261216.sh`, log
  `Launchers/logs/manual_pmc_20261216.log`) once no other job runs.

## One schedule for all daily complaint tweets (user 2026-12-16)
- launchd `com.sandeep.twitter.msedcl.daily2215` (22:15) is the ONLY schedule for complaint tweets from @AppKiAawaz.
  It runs `post_msedcl_complaint.py` (default `--topic all`): every enabled topic in `TOPICS`, in order (today: MSEDCL,
  then PMC), one after the other with a 60-150 s human gap, one browser session at a time.
- New complaint later: add one entry to `TOPICS` (label, handles, prompt, angles, fixed drafts, `deepseek_only`,
  `always_date`, `max_tags`). No new schedule, script or launcher. Pause one with `"enabled": False`.
- The label and file name still say "msedcl" (kept so the running jobs and logs do not break).

## 2026-12-16: InternSafar campaign fixed (0 posted since 15 Dec)
- Cause: X's composer changed to a plain textarea ("What's happening?"); `x_poster.py` looked for the old draft-js
  editor -> "No compose textbox found" on every tweet, run stopped after 3 failures (15 Dec 06:00 / 12:30, 16 Dec 06:00).
- Fix in `x_poster.post_tweet` (`_post_via_textarea`): x.com/home composer, empty the box, type key by key, check the
  box holds exactly the tweet and every must-contain handle, pause, Post, confirm the box cleared. The old paste path
  stays as the fallback when no textarea is shown. Backup `x_poster.py.bak_20261216`.
- Tested 16 Dec 21:16-21:24: 3 live tweets (`run_other_states_campaign.py --campaign internsafar_cascade_to_colleges
  --max 3`), all POSTED OK, 0 failed.
- Open: 16 Dec 12:30 run skipped with "Instagram event campaign running" although none ran (the check matched some
  other process).

## 2026-12-16: wording rotation (no two consecutive tweets alike)
- User: consecutive posts had almost the same text (prepared #656 / #657 both "A crucial link is missing in the job
  market..."), because the prepared pool is used in creation order and neighbours were generated alike.
- `Python_Scripts/wording_rotation.py`: 50 wordings picked from the pool made with the NVIDIA keys (590 of 1009), no two
  more than 55% alike and no two with the same first 4 words; ordered so each is as different as possible from the
  one before (neighbours: max 25% alike, average 10%). Table `wording_rotation` + `wording_rotation_state` in
  `Database/campaigns.db` (backup `campaigns.db.bak_20261216`). Position moves on only after a POSTED tweet; after
  position 50 it starts again at 1 (`laps` counts the rounds). `python3 wording_rotation.py --show <campaign>`.
- `run_other_states_campaign.py` uses the rotation when the campaign has one, else the prepared pool as before.
  Built for `internsafar_cascade_to_colleges`.
- New wordings need working NVIDIA keys (16 Dec: all keys failed, 403 / 404). When they work: refill with
  `prepare_wordings.py`, then rebuild with `wording_rotation.py --build <campaign> --n 50`.

## Third daily complaint: MyGate feature request (2026-12-16)
- Topic `mygate` in `TOPICS` (post_msedcl_complaint.py), to @MyGate_com, posted in the same 22:15 run after MSEDCL and
  PMC (60-150 s apart). Request from the society Venkatesh Flora, Mundhwa, Pune 411036: a resident setting so that
  security can NOT approve entry on the resident's behalf (cases where guards approved unwanted entries).
- The text as given is ~320 characters (over 280) and the same text daily would be a duplicate: DeepSeek rewords it
  daily (rotating angles), keeps the society name and request, date added at the end; fixed drafts if DeepSeek fails.
- One Telegram per run: "Complaint tweets (@AppKiAawaz): N posted, M failed" + OK / FAILED (no per-tweet messages).

## Fourth complaint (2026-12-18): PMC parking at the Hadapsar station crossroad
Same script, account and 22:15 run (`post_msedcl_complaint.py`, @AppKiAawaz, Brave), topic `pmc_parking` in `TOPICS`.
To @PMCPune @CPPuneCity: vehicles parked / encroaching at the crossroad near Hadapsar railway station make it very
narrow; two cars crossing each other get into a deadlock. Redrafted by DeepSeek for EVERY post (angle rotates, checked
against earlier tweets of this topic), date added at the end. Test: `--topic pmc_parking --dry-run`.

## @bangles65 likes (user 2026-12-26)
`Python_Scripts/like_founders.py`, daily **23:10** (`Launchers/scheduled_bangles_likes.sh`, launchd
`com.sandeep.twitter.bangleslikes.daily2310`, hard stop 25 min): at most 3 likes on X posts about builders / founders /
investors / funding / grants / accelerators / startups (one keyword group per day, Latest tab, lang:en, min 5 likes,
crypto / giveaway / politics filtered). Never the same post twice (`Database/bangles_likes.db`). A like counts only when
X shows "Liked". Telegram: status line every run; FAILED on any error, NOT run if the login is wrong.
Also 26 Dec: InternSafar tweets weekly (Mon 12:16), MP replies 1 per run on alternate days (06:00 + 13:50).

- 2026-12-26 (user): after the likes, ONE short appreciative reply (DeepSeek, 6-22 words, no links / hashtags / @mentions, skips sensitive posts, not similar to the last 10) under each liked post, 60-150 s apart; stored in `Database/bangles_likes.db` (comment, comment_result). Hard stop 40 min. Telegram: 'N like(s), M reply(ies)'.
- 2026-12-27 (user): the likes trust X's search - the top results of the day's search are liked (no own keyword check). Still skipped: ads, replies, already liked, crypto / politics spam. AI (DeepSeek) is used only for the replies.

## X likes: "not confirmed" fixed (2026-12-28)
like_founders.py checked the like in the wrong place on X's new layout (the post link also exists outside the post), so every
real like was reported "not confirmed" and the run stopped after one like. Now the check uses the post (article) that
contains the link; liked = label ends "Liked", testid "unlike" or aria-pressed=true. Tested 28 Dec: 3 search likes
confirmed and in the Likes list. Test script: `Python_Scripts/_probe_like_bangles.py [--skip-a] [--n N]`.

## @bangles65 likes: Sandeep's search keywords (2026-12-28)
`config/x_com_search_keywords.txt` (sent by Sandeep on Telegram, 177 keywords in 10 sections: investment, funding,
grants, accelerators, AI, crypto / Web3, investor intent, sectors, India). `like_founders.py` searches ONE keyword per
night, exactly as written, on X's Top tab (as Sandeep tested), in list order from 28 Dec ("investment"), then starts
again. Sandeep: use them even when the results are not perfect. Crypto / Web3 / token words are no longer skipped;
still skipped: adult, gambling, giveaways, politics, tragedy. To change the words, edit the file (a blank line + a
section title starts a new section; section titles are not searched).

## 6 likes, 3 replies (user 2026-12-30)
`scheduled_bangles_likes.sh` runs `like_founders.py --max 6 --max-replies 3`: up to 6 likes a day (60-150 s apart), DeepSeek
replies only under the first 3 liked posts. Takes about 16-20 min; the 14:12-14:37 window and 25-min hard stop still apply.

## X special run: one like per keyword (2026-12-30)
See `README_x_investor_likes_special.md` (likes only, @bangles65, keywords 1-100 on 30 Dec; 101-177 later).
