# KimiStudio on the Mac: CadraThon poster with Kimi

Purpose: leave the Mac running. It keeps asking Kimi (NVIDIA free endpoint) for three CadraThon poster designs, in parallel, until each one answers. Nothing else in this pack is needed.

Everything in this folder is relative: you can unzip it anywhere (for example `~/KimiStudio`).

## 0. On Sandeep's Mac (Seagate disk, 2026-12-21)
- Project: `/Volumes/Seagate/Claudes/KimiStudio`; `.venv` is already set up.
- Start: double-click **`Run_Kimi_CadraThon.command`**. It asks Kimi for A, B and C **one after another** (one request
  to NVIDIA at a time) and keeps trying **until all three are done** (`--until-done`). It runs in the background;
  the window only shows the log, so closing it does not stop the run.
- Stop: double-click **`Stop_Kimi.command`**.
- Terminal instead: `cd /Volumes/Seagate/Claudes/KimiStudio && source .venv/bin/activate && caffeinate -i python3 retry_kimi.py --until-done`
- New options in `retry_kimi.py`: `--until-done` (no time limit), `--parallel` (old behaviour, all variants at once).
- Telegram: when Kimi has made a poster, a message (which variant, what is still waiting) and the poster file.

## 1. One-time setup (about 10 minutes)

1. Python 3.10 or newer. Check with `python3 --version`. If it is older or missing, install it from python.org or with `brew install python`.
2. Open Terminal in the folder:
   ```
   cd ~/KimiStudio
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   Every time you open a new Terminal window, run `source .venv/bin/activate` again from this folder.
3. The API keys are already in `keys/` (see section 2).
4. Check the setup (free, no design is requested):
   ```
   python3 retry_kimi.py --list
   ```
   It should print the three prompts (A, B, C) and `keys found: <number>`.

## 2. The API keys

All key files are already in `keys/`, because this zip is only for your own Mac.

- `key1.json` ... `key41.json`: Kimi on NVIDIA. Each file holds `{"api_key": "nvapi-..."}`. The overnight runner picks a random one for every attempt. A rejected key (403) is skipped at once and another is tried.
- `deepseek.json`: DeepSeek, for the drafting scripts. Use it with `--provider deepseek`, for example `python3 redraft_text.py --input my_draft.txt --provider deepseek --ask`.
- On 21 Dec, a test of the 41 Kimi keys gave: 12 rejected (403: key9, key31 to key41), 10 rate limited (429), 19 no answer in 25 s. The 12 rejected ones are harmless but useless. You may delete them.
- Because the zip holds working keys, do not upload it, e-mail it or put it in Git or a shared drive. Delete the zip after unzipping if you like.

## 3. Start the overnight run

```
cd ~/KimiStudio
source .venv/bin/activate
nohup caffeinate -i python3 retry_kimi.py > retry.out 2>&1 &
```

- `caffeinate -i` stops the Mac from idle-sleeping while the script runs.
  Also check System Settings > Battery / Energy that the Mac does not sleep when the display is off (the lid must stay open on a laptop).
- The script runs three workers at once, one for each prompt file (`prompts/cadrathon_A_purple.txt`, `_B_dark.txt`, `_C_light.txt`).
- Each worker repeats: free model check, then one design request (10 minutes per reply, 3 tries inside it), then a 20-minute pause if it failed, using a fresh random key each time.
- A worker stops when its poster is saved, or after 12 hours. A notification pops up when a poster is ready.

Options:
```
python3 retry_kimi.py --only A            # one variant only (A, B, C or a mix like AC)
python3 retry_kimi.py --every 10          # wait 10 minutes between attempts (default 20)
python3 retry_kimi.py --max-hours 24      # run longer (default 12)
python3 retry_kimi.py --call-timeout 15   # wait up to 15 minutes for one Kimi reply (default 10)
```

## 4. Watching it

```
tail -f logs/retry_kimi.log       # live; press Ctrl-C to stop watching, the job keeps running
ls output/posters                 # finished posters
```

Stop everything: `pkill -f retry_kimi.py`.

## 5. Reading the log

Each attempt writes two lines: the free model check, then the result.

| Log text | Meaning | What to do |
|---|---|---|
| `model check -> listed ... tiny chat test: answered in 3s` | The model exists and the server answers this key | Good sign. The real design request should work. |
| `tiny chat test ... key rejected (403)` | This key is refused. The model list is public, so only the chat test shows it. | The run tries another key at once. If many keys show this, replace them. |
| `tiny chat test ... rate limited (429)` or `no answer in 40s (server busy)` | The free server is overloaded or limiting that key | Keep waiting. |
| `read timed out` | NVIDIA accepted the call but did not answer in time. The server is busy, or the reply is long. | Keep waiting. Try `--call-timeout 20`. |
| `server busy (429/5xx)` | NVIDIA queue is full | Keep waiting. |
| `key rejected (401/403)` | The key is wrong, expired or revoked | Replace the key files. |
| `model check -> not_listed` | The model name is no longer on NVIDIA's list | After 5 in a row that worker stops. The model was removed or renamed. Retrying will not help. |
| `could not reach NVIDIA` | The Mac has no internet, or DNS fails | Check the network. |
| `Kimi answered but not with usable JSON` | A reply arrived but could not be read | It tries again by itself. |
| `SUCCESS ... output/posters/Cadrathon_kimi_A_<HH-MM>_portrait.png` | Done for that variant | Copy the files back. |

## 6. What comes out

For each variant (A purple-led, B dark, C Cadra-led light):
- `output/posters/Cadrathon_kimi_<A|B|C>_<HH-MM>_portrait.png` is the poster.
- `output/posters/Cadrathon_kimi_<A|B|C>_<HH-MM>_caption.txt` is the post caption and hashtags.
- `data/design_poster_Cadrathon_kimi_<A|B|C>_<HH-MM>.json` is the design Kimi chose. This is the editable source.

Copy these back to Windows. To tweak a design without asking Kimi again, edit the JSON and redraw (free, works on either computer):
```
python3 make_design_poster.py --from-json data/design_poster_Cadrathon_kimi_A_<HH-MM>.json --format portrait --out output/posters/Cadrathon_kimi_A_edit
```

## 7. What the prompts ask for

`prompts/cadrathon_common.txt` holds the shared brief, and each variant file starts with its style direction followed by that same text.
- The two source posters are sent to Kimi as pictures, in this order:
  1. `input/WhatsApp Image 2026-12-18 at 12.46.04.jpeg` is the official poster made by Cadra.
  2. `input/cadrathon_designed_here_16-03.png` is the PlacementHub poster designed in-house.
- Kimi must combine the best of both and must include: the original two-colour CadraThon title with the tagline "Proof of work is the hiring signal.", the round "Cadra Certified" seal, and the terminal window directly below the title.
- No prize amount, date or deadline is printed. Those are not decided yet.

The ready-made pictures live in `data/_cache/`: `cadra_wordmark.png`, `cadra_badge.png`, `cadra_terminal.png` (and `cadra_header.png`). Kimi only arranges them. It cannot change them.

If you change the wording, edit `cadrathon_common.txt` and paste the change into all three variant files.

## 8. The `shared/` folder

Everything that lived outside the project on the Windows PC is copied into `shared/`, and `config.json` points there.

| Now (in this pack) | Was on Windows |
|---|---|
| `shared/logos/` (PlacementHub logo, alt logo, P icon, InternSafar) | `...\Claudes\Competition Management System\certificate\placementhub_logo_clear.png` and `...\Claudes\Logo\*.png` |
| `shared/images/Bizathon_Standee_6ft_x_2ft_Approved_Design.png` (needed by `make_standee.py`) | `...\Claudes\Logo\New folder\` |
| `shared/fonts/` (Segoe UI family, Georgia, Gabriola, Monotype Corsiva, Arial) | `C:\Windows\Fonts` |
| `shared/pitch_decks/` (the `build_v0x.js` scripts and `PlacementHub Pitch Deck v02.pptx`) | `...\Claudes\investment\fundraising\pitch_decks\` |
| `keys/` (the Kimi key files) | `...\Claudes\nvidia_keys` |

Notes:
- Fonts: Segoe UI and the other fonts are Microsoft fonts, normally licensed with Windows. They are copied only so the Mac draws the same type. Keep this pack private.
- The pitch-deck `build_v0x.js` files still have Windows paths for the facts file (`C:\Users\sandeep\...`). To use them on the Mac, change the `FACTS` line near the top to `data/facts_pitch_placementhub_v06.json` (or the matching file) and pass the spec file as the first argument. They also need Node.js and `npm install` in that folder. None of this is needed for CadraThon.
- `config.json` in this pack is the Mac version (all paths relative, forward slashes). The Windows project keeps its own `config.json`.

## 9. What is in this pack

The whole project, except the old PNG pictures that have nothing to do with CadraThon. What was left out: all other posters, certificates, standees, GPT Guru, iLEAD, Dyal and Bank of Maharashtra PNGs under `output/`, a few old certificate and poster PNGs under `input/`, and earlier zip files. All Python scripts, `data/`, the text, PDF, Word and PowerPoint outputs, and the CadraThon pictures are included.

```
KimiStudio/
  README_MAC.md  README.md  requirements.txt  config.json (Mac version)
  retry_kimi.py                  the overnight runner
  make_design_poster.py  poster_compose.py  kimi_common.py  kimi_config.py
  make_poster.py  make_deck.py  make_cert.py  make_doc.py  make_standee.py  redraft_text.py  revise_pitch.py
  prompts/                       cadrathon_A_purple.txt  _B_dark.txt  _C_light.txt  cadrathon_common.txt
  input/                         briefs and drafts, the CadraThon posters, the two source posters, OpenAI logos
  data/                          saved designs and facts; _cache/ holds the Cadra pictures
  output/                        text, PDF and PowerPoint outputs, plus the CadraThon posters made so far
  shared/                        logos, images, fonts, pitch-deck scripts (section 8)
  keys/                          the Kimi key files
```

## 10. If something goes wrong

- `ModuleNotFoundError`: you are outside the virtual environment. Run `source .venv/bin/activate`.
- `pip install pymupdf` fails: update pip (`pip install -U pip`) and try again, or install Xcode command line tools (`xcode-select --install`).
- `Key file not found` or `keys found: 0`: the `keys/` folder lost its files. See section 2.
- Text looks wrong on a poster: a font is missing from `shared/fonts/`.
- A worker stopped with "gave up: time limit reached": start again, optionally with `--max-hours 24`.
- Every attempt shows `read timed out` for hours while the model check says `listed`: NVIDIA's free queue is full. Keep it running; running only `--only A` lowers the load.

## Free-form SVG poster (make_svg_poster.py, added 25 Dec 2026)
Kimi (DeepInfra key `keys/deepinfra.json`) draws the whole poster as SVG, so it is not limited to the 3 template themes.
Headless Chrome renders it to PNG locally. The logo goes where Kimi wrote `href="LOGO"`.
```
.venv/bin/python make_svg_poster.py --brief prompts/xmas_newyear_2027.txt --out output/posters/xmas_newyear_2027
.venv/bin/python make_svg_poster.py --brief x.txt --out output/posters/x --from-svg output/posters/x_10-18_raw.svg   (re-render, free)
```
Cost: about $0.17 per poster (Christmas 2027: 757 tokens in, 18,203 out, 13,175 of them reasoning; 224 s). Each reply is saved in `logs/svg_reply_*.txt`.
