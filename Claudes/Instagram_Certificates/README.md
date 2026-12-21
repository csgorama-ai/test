# Instagram_Certificates

Posts competition certificates (one image = one Instagram post) on **@internsafar2026**.
Later this may move to a "PlacementHub Official" account (task 51, not set up yet).

**On demand only.** There is no schedule and nothing watches the folder (user 2026-12-20).

## How to run
1. Put the certificate images (PNG / JPG) in `input/`.
2. Set the caption details for this batch in **`event.json`** (event, college, dates, hashtags).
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
Edit `event.json` (event name, college, dates, hashtags). It is now set for Dyal Singh College, Karnal.
File names from a zip with `winner/` and `participant/` folders: add `_Winner` to the winners' names (1st position),
`_Winner_2ND` for 2nd position; participants need no suffix.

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
- 2026-12-20: second batch, Dyal Singh College, Karnal (zip `Dyal_Singh_College.zip`): 3 winners + 3 participants
  posted; profile 16 posts, no duplicates. Event details moved to `event.json`; PDFs in `originals_pdf/Dyal_Singh_College/`.
