# SmallNotFrequent (Seagate copy): old one-off Twitter/X tweet tools and Instagram liker, kept for reference
Two Windows-era projects that are rarely used: `tweetsALL` (a Streamlit tweet manager plus Selenium poster and retweet
engine for civic-complaint tweets, with a NSE market-briefing emailer) and `Instagram/Working` (a Selenium Instagram
liker). Scripts use `.bat` launchers and Windows paths; the Mac-era scheduled tweets run from `Twitter_Campaigns`
instead. `tweetsALL - Copy` is a stripped older duplicate of `tweetsALL` (June 2026).
**Which copy is live:** this Seagate copy holds the real code and data (`tweetsALL` 1.2 GB, `Instagram` 84 MB).
The `~/Downloads/Claudes/SmallNotFrequent` copy has only empty folder skeletons for these two and instead holds
`LinkedIn_Like`, `LinkedIn_post` and `Scrape_aishe` (see the README there).
Status: **by hand / parked**. No launchd job or Launchers script references this folder (checked 2026-12). The central
`/Volumes/Seagate/Claudes/README.md` lists it as "one-off Instagram / tweet scripts, rarely used".
| File / folder | What |
|---|---|
| `tweetsALL/tweet_app.py` | Streamlit dashboard: tweet categories, post / edit tweets (imports the `migrate_*` modules) |
| `tweetsALL/post_tweet.py`, `update_tweet.py` | Selenium posting of a category's tweet on X; log in `logs/post_tweet.log` |
| `tweetsALL/retweet_engine.py`, `run_retweets_backend.py`, `rly1.py` | Retweet engine (Firefox) |
| `tweetsALL/migrate_*.py`, `insert_*.py` | One-off scripts that load tweet texts (PMC roads, MSEB outages, Jio spam, etc.) into `tweets.db` |
| `tweetsALL/tweets.db` | SQLite tweet store (57 KB, last changed 2026-08-30) |
| `tweetsALL/nse/` | `nse_briefing_emailer.py` (NSE/market HTML email briefing) and `.bat` launchers |
| `tweetsALL/*.bat` | Windows launchers: `01_LAUNCH_..._STREAMLIT_DASHBOARD.bat`, `02_/03_..._RETWEET_ENGINE...`, `alltweets.bat`, `retweet.bat` |
| `tweetsALL/CLAUDE.md`, `readme.txt` | Agent notes and a short purpose text |
| `tweetsALL/logs/`, `Archive/` | Run logs and screenshots; Archive is empty |
| `Instagram/Working/` | `instagram_liker-SeleniumWorking.py`, `Zinstagram_liker-comment.py`, `like_logs/` (screenshots) |
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only (engine `Launchers/cleanup_caches.py`) |
How to run: Windows only as written (double-click the `.bat`; the dashboard is `python -m streamlit run tweet_app.py`).
The `.bat` files contain a hard-coded `cd` to the Downloads copy path, which has no code, so they would need editing on
the Mac. Not tested on the Mac; unclear whether they still work. Secrets: none seen in the files read (X login lives in
the browser profile); `tweetsALL/CLAUDE.md` mentions OpenAI / email settings, not read in depth.
