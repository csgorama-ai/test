# Instagram_Designer_Comments: appreciation comments from jain35

Two scripts, both posting as **jain35** (Firefox profile `shared/firefox_profile_jain35`, the PlacementHub lane of
Instagram_College_Comments, whose posting code they reuse). Kimi K3.1 Pro on DeepInfra (vision, key
`KimiStudio/keys/deepinfra.json`) looks at the post's picture + caption and writes the comment. No links, hashtags or
promotion; at most one emoji. Stories are not used (a story reply is a private message). Human pace; one Instagram
run at a time (`shared/ig_run.lock`).

| Script | What | Schedule |
|---|---|---|
| `comment_designer.py` | ONE comment a day on **@soul__n__souk** (designer: handmade jewellery, corporate gifts; old name sparklebysalika) - newest post / reel not commented yet, appreciating the item shown | daily **12:00**: `com.sandeep.instagram.designer.daily1200` -> `Launchers/scheduled_designer_comment.sh` (hard stop 20 min) |
| `comment_weekly.py` | ONE comment per account per week on the 12 accounts in `weekly_accounts.txt` (friends / small businesses; the Instagram_Automation list) | **Sunday 12:20**: `com.sandeep.instagram.weekly.sun1220` -> `Launchers/scheduled_weekly_instagram_comments.sh` (hard stop 90 min) |

Data: `data/designer.db` and `data/weekly.db` (a post is never commented twice). Logs: `logs/`. Telegram after each run.
By hand: `python3 comment_designer.py --dry-run` / `python3 comment_weekly.py --dry-run [--only handle]` (writes the
comment, posts nothing). Python: `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`.

History: 24 Dec 2026 built; first designer comment on reel DhR63d7Nihb (earrings); weekly list 13 -> 12
(sparklebysalika = @soul__n__souk).
