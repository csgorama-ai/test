# Instagram_Certificates

Posts competition certificates (one image = one Instagram post) on **@internsafar2026**.
Later this may move to a "PlacementHub Official" account (task 51, not set up yet).

**On demand only.** There is no schedule and nothing watches the folder (user 2026-12-20).

## How to run
1. Put the certificate images (PNG / JPG) in `input/`.
2. Check the caption details in `post_certificates.py` (see "Before a new event" below).
3. Double-click **`Post_Certificates.command`**.
   - Optional first: a dry run that stops before Share. In Terminal, run
     `./Post_Certificates.command --dry-run --max 1`, then look at `logs/dry_*.png`.
4. Wait for the Telegram message: "Instagram certificates (@internsafar2026)" with the posted, failed, unclear
   and left counts, plus any ACTION lines.

Nobody needs to watch the run. It posts at most 10 per run (`--max N` changes this). Anything left stays in `input/`;
double-click again for the rest.

## Folders
| Folder | What is in it |
|---|---|
| `input/` | Certificates waiting to be posted |
| `processed/` | Posted (Instagram showed "post shared") |
| `needs_check/` | Share was clicked but there was no confirmation. Never reposted automatically. Open the profile; if the post is missing, move the file back to `input/` |
| `logs/` | Run logs `post_certificates_<time>.log`, failure screenshots `fail_*.png`, `block_until.txt` |
| `originals_pdf/` | The PDF certificates from the iLEAD zip |

## Captions
Built from the file name `PlacementHub_Certificate_<First>_<Last>_<type>.png`:
- `_Winner` -> "Congratulations, <name>! Winner of the PlacementHub ..."
- `_Winner_2ND` -> "... on securing 2nd position ..."
- `_Full_College` (or anything else) -> "Well done, <name>, for taking part ..."

### Before a new event
The event details are fixed near the top of `post_certificates.py`: `EVENT`, `COLLEGE`, `TAGS`, and the dates
("23 Nov - 8 Dec 2026") in `caption_for()`. They are set for the iLEAD Kolkata Intercollegiate Business Case
Competition. Change them (or ask the agent) before posting certificates from another event or college.

## How it behaves
- A fresh Brave for every post: open, post one certificate, close. Gap of 60-150 s between posts.
- Brave profile `~/Downloads/Claudes/Instagram_Internsafar/brave_profile`, debug port 9227 (same as the comment runs).
- Holds `/Volumes/Seagate/Claudes/shared/ig_run.lock` while running. It does not start while an Instagram comment /
  DM run is going, and those runs (and the scheduled wrapper `scheduled_instagram.sh`) wait for it.
- Stops on:
  - an Instagram block / "try again later": no posting for 45 min (`logs/block_until.txt`);
  - logged out: log in with `Instagram_College_Comments/launchers/00_FIRST_TIME_LOGIN_Internsafar_Brave.command`;
  - 2 failures in a row.
- The crop is set to "Original" so the whole certificate shows.

## History
- 2026-12-20: built (task 50); the 9 iLEAD certificates posted. Changed to one Brave session per post after the page
  handle was lost twice in one long session.
