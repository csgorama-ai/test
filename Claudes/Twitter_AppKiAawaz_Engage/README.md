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
