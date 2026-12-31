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
