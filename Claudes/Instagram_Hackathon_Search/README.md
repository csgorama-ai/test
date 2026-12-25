# Instagram_Hackathon_Search: find college hackathon posts, comment GPT Guru

On demand only (not scheduled). Account **@internsafar2026** (Brave profile `~/Downloads/Claudes/Instagram_Internsafar/
brave_profile`, port 9227). One Instagram run at a time (`shared/ig_run.lock`); a block page = stop + 45-min pause.

| Script | What |
|---|---|
| `search_hackathons.py --max 50 --hard-stop-min 60` | Instagram keyword / hashtag searches for college hackathons; opens each post (6-15 s apart), keeps posts with hackathon + college words from 2026 on; CSV saved after every record -> `data/hackathons_<time>.csv` + Telegram |
| `comment_gpt_guru.py --csv data/hackathons_<time>.csv` | one GPT Guru comment per account (opening varies), skips past events, accounts already commented and posts that limit comments; 60-150 s apart; log `data/comments_done.csv` |

Done 22 Dec 2026: 70 posts found (2 searches), 54 comments posted.
Notes: works in a fresh tab (Brave restores old tabs and closed the working one - fixed); `logs/_chain.sh` was a one-off
"search, then comment" chain.
