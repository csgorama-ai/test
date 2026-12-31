# Twitter_AppKiAawaz_Engage: likes + follows on x.com as @AppKiAawaz

Engagement only - no tweets, replies or comments (commenting was paused because of X's "Unlock more on X" check).
Microsoft Edge profile `~/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile`, port 9233; the browser is opened, the
account checked and closed through `Twitter_Campaigns/Python_Scripts/post_msedcl_complaint.py` (shared code, unchanged).

`engage_x.py --cycles 3 --likes 3 --follows 1`: per cycle read the home timeline (scroll up and down), like ~2 posts
there, open up to 4 profiles of people seen, like 1 post on a profile, follow 1 account not yet followed. Clicks are
real mouse events at the button (X ignores element clicks). 20-60 s between likes, 60-150 s after a follow, 3-6 min
between cycles. Block / limit page or login page -> stop, Telegram, 45-min pause. `data/engage.db`: never the same like
or follow twice.

Schedule: daily **11:00** (moved from 22:15 on 24 Dec 2026): `com.sandeep.twitter.appkiaawaz.engage.daily2215` ->
`Launchers/scheduled_x_engage.sh` (`CYCLES`, `LIKES`, `FOLLOWS` at the top; hard stop 60 min; skips while another x.com
run is going). Telegram summary + screenshot after each run.

## Moved from Edge to Firefox (user 2026-12-30)
Edge kept losing the Selenium link and many likes were "not confirmed". Now: own Firefox profile
`~/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile` (signed in by Sandeep 30 Dec), Marionette port **2833**
(set in the profile's user.js; 2830 = @bangles65 / LinkedIn, 2831 = Instagram @jain35). `engage_x.py` opens it,
attaches ONLY to port 2833 (never to another Firefox), checks the account, clicks with a real pointer click
(as @bangles65), closes it at the end. `ENGAGE_BROWSER=edge` = the old Edge way (profile kept, not used).
Wrapper `Launchers/scheduled_x_engage.sh`: preflight + close on the Firefox profile. Schedule unchanged: 15:22, 45 min.
Test 30 Dec 17:33: logged in, 1 like (PTI_News), confirmed, Firefox closed. Backups `*.bak_20261230_firefox`.

## Likes first, then scrolling (user 2026-12-30)
Each cycle: open the home timeline -> the cycle's 3 likes straight away (only short scrolls to bring new posts on
screen, 20-60 s between likes) -> then 1-2 min of scrolling / reading WITHOUT liking -> then profiles for the follow
(a like on a profile only if the timeline gave fewer than 3). Backup `engage_x.py.bak_20261230_likesfirst`.
