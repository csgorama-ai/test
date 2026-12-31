# Instagram_Designer_Comments: appreciation comments from jain35

Two scripts, both posting as **jain35** (Firefox profile `shared/firefox_profile_jain35`, the PlacementHub lane of
Instagram_College_Comments, whose posting code they reuse). Kimi K3.1 Pro on DeepInfra (vision, key
`KimiStudio/keys/deepinfra.json`) looks at the post's picture + caption and writes the comment. No links, hashtags or
promotion; at most one emoji. Stories are not used (a story reply is a private message). Human pace; one Instagram
run at a time (`shared/ig_run.lock`).

| Script | What | Schedule |
|---|---|---|
| `comment_designer.py` | ONE comment a day on **@soul__n__souk** (designer: handmade jewellery, corporate gifts; old name sparklebysalika) - newest post / reel not commented yet, appreciating the item shown | daily **12:00**: `com.sandeep.instagram.designer.daily1200` -> `Launchers/scheduled_designer_comment.sh` (hard stop 20 min) |
| `comment_weekly.py` | ONE comment per account per week on the 12 accounts in `weekly_accounts.txt` (friends / small businesses; the Instagram_Automation list) | **Sunday 20:05** (27 Dec; was Sun 22:50, before that Sun 12:20): `com.sandeep.instagram.weekly.sun1220` -> `Launchers/scheduled_weekly_instagram_comments.sh` (hard stop 80 min, ends before the 21:30 Suneel run) |

Data: `data/designer.db` and `data/weekly.db` (a post is never commented twice). Logs: `logs/`. Telegram after each run.
By hand: `python3 comment_designer.py --dry-run` / `python3 comment_weekly.py --dry-run [--only handle]` (writes the
comment, posts nothing). Python: `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`.

History: 24 Dec 2026 built; first designer comment on reel DhR63d7Nihb (earrings); weekly list 13 -> 12
(sparklebysalika = @soul__n__souk).

## @suneelcoach - one comment a day (user 2026-12-26)
Same script and pattern as @soul__n__souk: `python3 comment_designer.py --target suneelcoach [--dry-run]`.
Own database `data/suneelcoach.db` (never two comments on one post, at most one a day), own log `logs/suneelcoach_*.log`.
Kimi (DeepInfra, sees the picture + caption) replies to the idea / tip of the post (communication, executive presence,
listening, leadership), 12-30 words, no links / hashtags / @mentions / promotion. Telegram "Daily comment (@suneelcoach)"
with the comment text and the link to the comment (the post link if Instagram does not show it).
Schedule: daily **19:02** (29 Dec: moved from 22:02, Campus now 22:00-23:00; 27 Dec: moved from 22:40, after the 21:30-22:00 Suneel campaign and before the 22:10 GPT Guru run; was 10:50 until 26 Dec) (`com.sandeep.instagram.suneelcoach.daily1050` -> `helper_scripts/suneelcoach_comment_daily1050.command`
-> `Launchers/scheduled_suneelcoach_comment.sh`, hard stop 7 min - a run takes ~1.5 min; was 20 min). @soul__n__souk is unchanged (default target, 12:00).
Dry run 26 Dec 15:54 on the "Merry Christmas!" reel: "A lovely reminder that leadership also means sharing joy ..." (not posted).

## Weekly comments twice as long (user 2026-12-30)
`comment_weekly.py`: Kimi writes 20-56 words in 2-3 sentences (was 10-28); the length check is 12-70 words (was 4-40).
Sunday 27 Dec comments were 17-24 words. Dry run 30 Dec on @bakingbros.co: 43 words, nothing posted.
Backup `comment_weekly.py.bak_20261230_len`. First real run: Sunday 3 Jan 20:05.
