# X special run: one like per search keyword (@bangles65)

First run: 30 Dec 2026, 22:18 (keywords 1-100). Sandeep's goal: X shows the account more investment posts, so
it can reach investors. This is done on X only, because LinkedIn is too sensitive for this kind of activity.

## What it does
- Account: **@bangles65** (verified, paid), the campaign Firefox `Twitter_Campaigns/firefox_profile`, port 2830.
- Keywords: `config/x_com_search_keywords.txt` (Sandeep's list, 177 keywords in 10 sections; section titles are
  not searched). Keywords are numbered in list order after duplicates are removed, so 1 = "investment".
- For each keyword:
  1. Clicks X's search box, types the keyword one key at a time (60-140 ms per key) and presses Enter (Top results).
  2. Likes the TOPMOST post on the results page without reading it (Sandeep, 30 Dec). Skipped only when it cannot
     be liked (already liked / no Like button) or it is the account's own post; then the next one down.
  3. Waits about 2 minutes (100-140 s) with the page still. There is no scrolling, because one like per keyword
     only needs the top result.
- Every 30 minutes: Firefox is closed for a 10-minute break, then opened again.
- **Likes only.** No replies, no reposts (reposts not tested enough yet).

## Safety
- ANY X warning (rate limit, "try again later", locked, unusual activity ...) stops the run at once.
- Two unconfirmed likes in a row count as a warning and also stop the run.
- Every stop sends a Telegram with the reason.
- Telegrams: at the start, every hour (count so far) and at the end.

## Time
About 2.5 minutes per keyword plus the breaks: 100 keywords take about 4.5-5 hours. For the first run, Sandeep
allotted **8 hours with nothing else running**.

## Files
| File | What |
|---|---|
| `Python_Scripts/x_investor_likes_special.py` | the run: `python3 x_investor_likes_special.py --from 1 --to 100` |
| `/Volumes/Seagate/Launchers/x_special_run_20261230.sh` | one-time 8-hour wrapper for the 30 Dec run: pauses every job due in the 8 h (not the Pumble digest), runs the script, then turns all schedules back on and starts the 03:55 Instagram run for its remaining time; Telegram "Schedules back on" |
| `logs/x_investor_likes_special_<date>_<time>.log` | log of each run (one line per keyword, the liked post link) |
| `Database/bangles_likes.db` (table `likes`) | every liked post, with the keyword in the `query` column; the same table as the daily likes, so no post is liked twice |

## How to run it again (e.g. keywords 101-177)
1. Pause the other jobs that use a browser for the run's duration, at least the X jobs, which share port 2830
   with LinkedIn. The 30 Dec wrapper shows how.
2. From `Twitter_Campaigns/Python_Scripts`: `nohup caffeinate -dims python3 -u x_investor_likes_special.py --from 101 --to 177 &`
3. Watch the log or the Telegrams. To stop it: `pkill -f x_investor_likes_special.py`, then close the Firefox
   (`pkill -f -- "-profile /Volumes/Seagate/Claudes/Twitter_Campaigns/firefox_profile"`).
4. A restart after a stop: use `--from <next keyword>`. Keywords already done are skipped automatically, because
   their posts are in the database.

## History
- 30 Dec 22:18: started with keywords 1-100. Keywords 1-12 used a search opened from the web address plus ~2 min of
  home-timeline scrolling between likes.
- 30 Dec 22:47 (Sandeep): restarted from 13 with the search typed into the search box and no scrolling in the gap.
- 30 Dec 22:52 (Sandeep): restarted from 15 - like the topmost post, no reading / content filter.
- 31 Dec 03:18: finished - 99 liked for keywords 1-100, 1 skipped (#21 "seeking investment opportunities", no likeable post), 0 unconfirmed,
  no X warning; 5 h 0 min with 5 breaks.
- Keywords 101-177: later, depending on the result of this run.
