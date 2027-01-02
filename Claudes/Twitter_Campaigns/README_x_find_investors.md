# X investor finder (@bangles65)

Built 31 Dec 2026, on Sandeep's request: find investors on X to connect with for startup funding.

## How it works
1. **X People search**, in the signed-in @bangles65 Firefox (port 2830). The search is typed into X's search box key
   by key, then the **People** tab. X's People results already show the name, @handle and bio, so no profile is opened.
   - Google is not used. X's People search gives the bio at once, and Google blocks the home IP, so it would need
     the hotspot. No hotspot is needed.
   - Searches: 25 investor terms (angel investor, venture capitalist, VC partner, general partner, seed / pre-seed,
     micro VC, solo GP, family office, LP, syndicate, impact / edtech / HR tech / SaaS / AI / deep tech investor,
     venture scout, operator angel, accelerator partner ...) × 14 places ("" = no place, India, Bengaluru, Mumbai,
     Delhi, Gurugram, Pune, Hyderabad, Chennai, Singapore, Dubai, London, San Francisco, New York) = 350 searches.
   - **Each term alone first.** Adding a place narrows People search a lot (test 31 Dec: "angel investor India" found
     1 account, "angel investor" found 33). DeepSeek reads the location from the bio.
2. **DeepSeek** reads the bios, 25 per call: investor yes / maybe / no, the kind (angel, VC, fund, family office,
   syndicate, accelerator, CVC, impact), focus, location, confidence and a short reason. Founders who only raise money,
   journalists, recruiters, traders, bots and news pages count as "no".
3. **Result:** `Database/x_investors.db` (tables `queries`, `accounts`) and **`Database/x_investors.csv`**: investors
   (yes / maybe), best first, with the profile link, kind, focus, location, confidence and bio.

## Human pace and safety
- The search is typed (60-140 ms per key); 3-5 slow screens per search; 20-40 s between searches; Firefox closed for
  10 minutes every 30 minutes.
- ANY X warning stops the run (Telegram). Telegrams: start, every hour (with the counts), end.
- Resume-safe: finished searches are remembered, and a new run continues with the next one.
- It uses the @bangles65 Firefox, which shares port 2830 with LinkedIn, so it must run in a window without the other
  X / LinkedIn jobs.

## Commands (from `Twitter_Campaigns/Python_Scripts`)
| Command | What |
|---|---|
| `python3 x_find_investors.py --until 06:10` | run until a time (stops 2 min before) |
| `python3 x_find_investors.py --max-searches 10` | a fixed number of searches |
| `python3 x_find_investors.py --status` | searches done, accounts, investors |
| `python3 x_find_investors.py --classify-only` | DeepSeek for accounts not yet classified + rebuild the CSV |

## Notes
- 31 Dec: X removed its `data-testid` labels. Result rows are read around each **Follow** button.
- 31 Dec: Firefox restarted itself after forced closes and dropped "-marionette", so the automation port stayed
  closed. Fixed in `x_poster.py` (and `Twitter_AppKiAawaz_Engage/engage_x.py`): Firefox is started with
  `MOZ_MARIONETTE=1`, which survives the restart.
- First test 31 Dec 04:05: "angel investor" + "venture capitalist" = 70 accounts, 26 yes, 25 maybe.

## Following them (31 Dec 2026)
`Python_Scripts/x_follow_investors.py`: @bangles65 follows the accounts rated `yes` / `maybe` (best first), at most
once each (columns `followed_at`, `follow_result` in `accounts`). Per account: open the profile, short look, click
its own Follow button ("Follow @handle"), check it shows "Following", then ~2 min still pause; 10-min break every 30
min; ANY X warning or 2 unconfirmed follows in a row stops it; Telegram start / hourly / end.
Options: `--max N`, `--until HH:MM`, `--only-yes`. First run 31 Dec 11:53 with every other job paused for the day
(`Launchers/x_follow_day_20261231.sh`, schedules back at 23:59): 198 accounts, first @EtoMunehiko followed 11:54.

## Unfollowing the old accounts (31 Dec 2026)
`Python_Scripts/x_unfollow_below_marker.py`: the Following list is newest first, so @AAPKarnataka (no. 177 on
31 Dec) is the marker. It and everything above it are kept. Everything below it is unfollowed straight from the list
(no profile opened, no investor check). Per account: click Following, then Unfollow, then check for "Follow", then
8-15 s. 5-min pause every 50. ANY X warning or 2 unconfirmed unfollows in a row stops it. Re-running resumes the
work. Options: `--max N`, `--marker HANDLE`, `--find-only`. Log: `logs/x_unfollow_below_marker_*.log`.
First run 31 Dec 18:07, after the follow run was stopped at 118 followed / 78 left: 33 unfollowed at 8-15 s, then
two did not confirm and it stopped at 18:21 (X limiting). Not retried that day.
**Daily since 1 Jan 2027, 2 cycles of 25 = 50 a day** (user 31 Dec 20:30; was one cycle of 30):
| Cycle | launchd | Command file | Call |
|---|---|---|---|
| 1 | `com.sandeep.twitter.bangles.unfollow.daily1100` | `helper_scripts/bangles_unfollow_daily1100.command` | `Launchers/scheduled_bangles_unfollow.sh 11:08 11:50 25` |
| 2 | `com.sandeep.twitter.bangles.unfollow.daily1600` | `helper_scripts/bangles_unfollow_daily1600.command` | `Launchers/scheduled_bangles_unfollow.sh 16:15 17:05 25` |

Windows **11:08-11:50 and 16:15-17:05**. (1 Jan: the 11:00 cycle did not start because the daily1100 plist named a
command file that did not exist - `bangles_unfollow.daily1100.command`; fixed 16:48. Since 1 Jan no two schedules
start less than 5 min apart.) Each cycle: at most 25 unfollows, 25-45 s apart, 3-min pause every 15, ends by its window end. Both windows are free
of the other @bangles65 X jobs (MP replies 13:50 / 23:42, likes 14:12, Monday tweet 12:16); it waits if one runs.
Log: `Launchers/logs/scheduled_bangles_unfollow.log`. When the log says "end of the Following list", the job is
done: `launchctl unload` both plists (`...unfollow.daily1100.plist` and `...unfollow.daily1600.plist`).
`x_unfollow_others.py` (profile-by-profile, feed-volume ranking) was replaced by this one and is not used.

## @bangles65: unfollow only (user 2026-12-31 20:35)
For about 2 days @bangles65 does nothing on X except the unfollow cycles. No likes, no replies, no tweets and no new
follows. These schedules are in `~/Library/LaunchAgents/_disabled/` (unloaded; all use the @bangles65 Firefox):
`com.sandeep.twitter.bangleslikes.daily2310` (likes 14:12), `com.sandeep.twitter.mpreplies.daily0600` (23:42),
`com.sandeep.twitter.mpreplies.daily1230` (13:50), `com.sandeep.twitter.internsafar.daily1230` (Monday 12:16 tweet).
`x_follow_investors.py` has no schedule; it is not run again until the user says so (78 investors not followed).
@AppKiAawaz (own Firefox) is not affected: `com.sandeep.twitter.appkiaawaz.engage.daily2215` stays on.
Turn them back on (only when the user asks) - per plist:
`mv ~/Library/LaunchAgents/_disabled/<name>.plist ~/Library/LaunchAgents/ && launchctl load ~/Library/LaunchAgents/<name>.plist`

## X List "Investors" instead of unfollowing (user 2027-01-01 18:10)
`Python_Scripts/x_add_to_list.py`: adds the investor accounts (`x_investors.db`, yes / maybe; followed ones first) to
@bangles65's List **Investors**. This is the user's manual way: on the profile, open the "..." (More) menu of their first
OWN post (reposts are skipped; with no post, the profile's own "..."), choose "Add/remove from Lists", click **Add** on
the "Investors" row, check that it turned into **Remove**, then close the picker. Each account is done once (columns
`listed_at`, `list_result`). Human pace: 0.6-1.8 s before clicks, 60-100 s between accounts. Any X warning, or 2 unconfirmed adds in a
row, stops it. Telegram: start and end. Test 1 Jan 18:21: @AIAngelInvestor LISTED.
**6 cycles of 10 a day:** launchd `com.sandeep.twitter.bangles.list.0720 / 1000 / 1250 / 1620 / 1855 / 2220` ->
`helper_scripts/bangles_list_<HHMM>.command` -> `Launchers/scheduled_bangles_list.sh <start> <end> 10` (35-min windows;
it waits for any other X run). Log: `Launchers/logs/scheduled_bangles_list.log`. Status: `python3 x_add_to_list.py --status`.
**Unfollow suspended** meanwhile: `com.sandeep.twitter.bangles.unfollow.daily1100` and `...daily1600` are in
`~/Library/LaunchAgents/_disabled/` (51 unfollowed on 1 Jan, 84 in total).
