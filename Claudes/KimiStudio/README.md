# KimiStudio

Scripts that ask Kimi (NVIDIA, free API) for content and design choices, then draw the file locally.
All paths (logos, key files, folders) are set once in `config.json`.

Run every command in PowerShell from this folder:

```
cd C:\Users\sandeep\Downloads\Claudes\KimiStudio
```

## PowerPoint (make_deck.py)

```
python make_deck.py --topic "Campus placement trends 2027" --ask
python make_deck.py --input brief.docx --slides 10 --audience "college TPOs" --ask
python make_deck.py --input "old deck.pptx" --mode improve --ask
python make_deck.py --input flyer.png --notes "Bizathon launch for principals" --facts data\facts_bizathon.json --ask
python make_deck.py --from-json data\Infrastructure_Monitoring.json --brand internsafar     (redraw only, free)
```

| Option | What it does |
|---|---|
| `--topic "..."` | Topic or focus of the deck |
| `--input <file>` | Brief or sample: `.txt` `.md` `.docx` `.pptx` `.pdf` `.png` `.jpg` |
| `--notes "..."` | Extra instructions, or a short description of a poster (backup if Kimi refuses the image) |
| `--mode auto/new/improve` | `new` writes from the brief, `improve` redesigns the sample. `auto` (default) picks `improve` for `.pptx` and images |
| `--slides N` | Content slides to ask for, 3 to 20 (default 11; a title slide is added) |
| `--audience "..."`, `--tone "..."` | e.g. `"investors"`, `"friendly"` |
| `--brand name` | Colours, font, logo and contacts from `config.json` -> `brands` (default `placementhub`) |
| `--facts <file.json>` | Dates, contacts and links Kimi must use exactly. See `data\facts_bizathon.json` |
| `--ask` / `--key-file <key.json>` | Call Kimi with the default key / a specific key |
| `--from-json <file>` | Redraw from a saved reply, no API call. Brand and facts are remembered |
| `--out <file.pptx>` | Output file (default `output\decks\<deck title>.pptx`) |

The slide layouts are: agenda, KPI cards, process, hub, timeline, bar chart, donut, comparison, 2x2 matrix, quote, closing.
The closing slide shows the contacts from `--facts`, or from the brand, never from Kimi.

## Instagram / WhatsApp poster (make_poster.py)

```
python make_poster.py --team "Team Eternal Petals" --college "Dyal Singh College" --rank "Winner" --position "1st Position" --event "Business Case Competition" --format all
python make_poster.py --team "..." --college "..." --rank "Runner-up" --position "2nd Position" --event "..." --format all --ask
python make_poster.py --template event --facts data\facts_bizathon.json --format story --ask
python make_poster.py --from-json data\poster_Team_Eternal_Petals.json --format square --photo team.jpg
```

| Option | What it does |
|---|---|
| `--template winner/event` | Result announcement (trophy or photo) or event promotion (dates, QR, button). Default `winner` |
| `--format square/portrait/story/all` | 1080x1080, 1080x1350, 1080x1920 (story / WhatsApp status), or all three. Default `portrait` |
| `--team --college --rank --position --event` | Facts, printed exactly as typed |
| `--facts <file.json>` | For event posters: event, dates, fee, website, email, whatsapp, qr |
| `--photo <file>` | Team or event photo instead of the trophy |
| `--kicker --headline --message --cta` | Type the wording yourself (always wins over Kimi) |
| `--ask` | Kimi writes the kicker, headline, message, caption and hashtags |
| `--input`, `--notes` | Sample poster or brief, and extra instructions for Kimi |
| `--brand`, `--from-json`, `--out` | Same as the deck |

Each run also saves `<name>_caption.txt` with the caption and hashtags to paste into Instagram or WhatsApp.
Without `--ask`, a standard wording is used (no API call). Check Kimi's caption before posting.

## Design poster from a brief or sample (make_design_poster.py)

For any theme or intent — not only winners and events. Give a written brief or an existing poster; Kimi reads the theme, content and intent, picks a layout, and this script draws a brand poster.

Theme, content and intent come only from `--input` (and optional `--notes`). Do not point this script at an unrelated facts file such as Bizathon.

**When to use the PlacementHub logo:** use it only for posts about placements, colleges, students or internships. For any other topic (for example a general news or policy post), the PlacementHub logo and brand footer are not needed. Note: the scripts currently have no switch to leave the logo out, because the default brand (`placementhub`) always adds it. Until one is added, remove the logo by hand from the finished image, or add a neutral brand without a logo to `config.json` -> `brands` and pass `--brand <name>`.

```
python make_design_poster.py --input data\brief_cadrathon_test.txt --ask
python make_design_poster.py --input "input\CadraThon Code-to-Career Competition Poster.png" --mode redesign --ask
python make_design_poster.py --input my_brief.txt --format story --notes "Instagram story, keep the headline short" --ask
python make_design_poster.py --from-json data\design_poster_CadraThon.json --format all
```

**Redesign a poster from another tool** (same content, new brand layout — no extra copy added):

```
python make_design_poster.py --input "input\CadraThon Code-to-Career Competition Poster.png" --mode redesign --ask
```

Use any `.png` `.jpg` `.pdf` (or similar) export from Canva, PowerPoint, Figma, etc. Kimi restyles what is already on that poster; it must not invent new slogans, points, dates or contacts. Optional `--notes` are layout/format hints only (e.g. size), not new content.

| Option | What it does |
|---|---|
| `--input <file>` | The brief or sample poster everything is based on: `.txt` `.md` `.docx` `.pdf` `.png` `.jpg` `.jpeg` `.webp` |
| `--mode auto/new/redesign` | `new` = design from a brief; `redesign` = restyle a poster from another tool with the same content; `auto` (default) picks `redesign` for poster images and `new` for text |
| `--format square/portrait/story/all` | Same sizes as `make_poster.py`. Default `portrait` |
| `--notes "..."` | Extra instructions about *this* input; in `redesign` mode, layout/format hints only |
| `--photo <file>` | Optional photo in the middle (instead of QR / accent mark) |
| `--kicker --headline --subhead --message --cta` | Typed wording always wins over Kimi |
| `--ask` / `--key-file` | Ask DeepSeek or Kimi to design the poster. Text briefs: random DeepSeek **or** Kimi (random `keyN.json`). Poster images: Kimi only (DeepSeek is text-only). Force one with `--provider deepseek` / `--provider nvidia`, or `--key-file` |
| `--brand`, `--from-json`, `--out` | Same idea as the other scripts (default out: `output\posters\design_<title>_<HH-MM>`) |

Layouts Kimi may choose: `hero`, `features`, `announce`, `checklist`, `quote`, `facts`.
Dates, links and contacts are taken from the input itself (`new` mode may fall back to brand footer contacts; `redesign` does not add contacts that were not on the sample). A poster **image** needs `--ask`. A text brief without `--ask` still gets a simple hero/facts poster (no API call).
Each run appends the current time (`HH-MM`, e.g. `16-56`) so earlier outputs are kept for comparison: `data\design_poster_<title>_16-56.json`, matching PNG(s), and `_caption.txt`.

Use `make_poster.py` when you already know it is a winner or event template with typed facts. Use this script when the starting point is a brief or another poster of any kind.

## Certificate (make_cert.py)

```
python make_cert.py --variant participant
python make_cert.py --variant participant --names data\sample_participants.csv --event "Bizathon 2027" --date "11 Feb 2027" --sign1 "..." --sign2 "..."
python make_cert.py --variant winner --name "..." --team "..." --college "..." --event "..." --date "..." --cert-id PH-2027-00001
python make_cert.py --variant participant --ask
```

- `--variant winner/runner-up/finalist/participant`. Winners keep the gold; participants get the brand violet.
- `--names <file.csv>`: columns `name, team, event, date, college, cert_id, rank` (only `name` is required).
  Gives one combined PDF for printing and a folder with one PDF per person.
- The team name in the line "as a member of team ..." is drawn in bold accent violet on a light violet wash, so it stands apart from the rest of the sentence. Every certificate made with `make_cert.py` gets this automatically, whatever the team name.
- Certificates no longer print the certificate ID, the verify line or the QR code (`no_verify` in each variant). The two signatory names are drawn at 11.4 pt. A long college name wraps onto up to 3 lines at full size. The word on the lower arc of the seal (WINNER, PARTICIPANT ...) sits in the same radial band as PLACEMENTHUB, clear of the inner circle.
- `--sign1-title` / `--sign2-title` set the role under each name (e.g. `--sign2-title "FACULTY COORDINATOR"`). `--dpi 300` gives a print-size PNG (default 110).
- Leave details out to keep the `[PLACEHOLDERS]`. The QR links to `verify_url` in `config.json` (set the real verify page there).

## Standee

| Ask Kimi | Redraw from saved JSON (no API call) |
|---|---|
| `python make_standee.py --ask` | `python make_standee.py --from-json data\kimi_standee_final.json` |

The standee still describes its design inside the script; `--input`, `--brand` and `--facts` are not added yet.

## General

- Every Kimi reply is saved in `data\`, so you can edit the wording by hand and redraw for free.
- `data\_last_reply.json` holds Kimi's raw reply from the last call, for troubleshooting.
- The free NVIDIA endpoint is often busy. The scripts retry up to 6 times on their own, so a call can take 1 to 3 minutes.
- Results go to `output\decks`, `output\posters`, `output\certificates` and `output\standees`.

## Run logs (logs\)

Every run of every script writes its own log file, so you can see later how a file was made:

- `logs\<date>_<time>_<script>.log` holds the exact command, the folder, everything the script printed (provider, model, key file name, retries, content check, saved files), any error or traceback, the exit status and how long it took.
- `logs\runs.csv` has one line per run (started, script, status, seconds, log file, command). Open it in Excel to find a past run, then open its log.
- Status is `ok`, `error` (the script stopped with a message), `exit N` (e.g. a wrong option), `crashed (...)` or `stopped` (Ctrl+C).
- API keys are never written: anything that looks like `nvapi-...` or `sk-...` is masked. Only the key file name is logged.
- The folder is set in `config.json` -> `folders` -> `logs_dir`, and is in `.gitignore`.
- This is done once in `kimi_config.py`, so a new script gets logging automatically when it imports `kimi_config`.

## Folder layout

```
KimiStudio\
  config.json       <- edit paths here (logos, key folder, Logo, investment, output folders)
  kimi_config.py    <- loads config.json for the scripts (no need to edit)
  kimi_common.py    <- reads input files and facts, calls Kimi (shared by the scripts)
  make_deck.py      make_cert.py      make_poster.py      make_design_poster.py      make_standee.py
  data\             <- saved Kimi replies (JSON)
  output\           <- generated files
  logs\             <- one log per run, plus runs.csv (index of all runs)
```

## Adding a path or logo

Add a line in `config.json`, for example under `"logos"`:

```
"newbrand": "C:\\Users\\sandeep\\Downloads\\Claudes\\Logo\\newbrand.png"
```

Use double backslashes in paths. In a script, `cfg.logo("newbrand")` or `cfg.folder("investment_dir")` returns the full path.

## Notes

- Facts (dates, email, WhatsApp, links, QR targets) are fixed inside each script and are never taken from Kimi.
- Never copy the `nvidia_keys` folder into this folder, GitHub or any shared drive.
- Needs Python with `python-pptx`, `reportlab`, `pymupdf`, `pillow`, `numpy` (already installed on this PC).
- Background and API tips: `Claudes\Logo\New folder\README_Kimi_on_NVIDIA.md`.

## Revise an investor pitch deck (revise_pitch.py)

Kimi rewrites the story and content of an existing deck (not only the look), using only the numbers and claims in a facts file.

```
python revise_pitch.py --input "C:\Users\sandeep\Downloads\Claudes\investment\docs\Pitch Deck\PlacementHub Pitch Deck v02.pptx" --facts data\facts_pitch_placementhub.json --ask
python revise_pitch.py --check data\pitch_v03_kimi.json --facts data\facts_pitch_placementhub.json      (checks numbers only, free)
```

- `data\facts_pitch_placementhub.json`: market figures, traction, milestones, use of funds, the competition route, contacts. Edit facts here.
- After the reply, every number is checked against the old deck and the facts; anything else is listed.
- Kimi's reply is saved as `data\pitch_v03_kimi.json` (never overwritten). Small edits by hand go in a copy, e.g. `data\pitch_v03_final.json`.
- The slides are drawn by `investment\docs\Pitch Deck\build_v03_kimi.js` (same look as v02):
  `node build_v03_kimi.js "C:\Users\sandeep\Downloads\Claudes\KimiStudio\data\pitch_v03_final.json"`. It never overwrites a deck (v03, then v03b, v03c ...).
- A whole deck is a long reply: the request waits up to 7 minutes, with 3 attempts.

### Revising from an earlier content JSON (`--base`)

Instead of reading a .pptx, Kimi can revise an earlier content JSON with a notes file of requests:

    python revise_pitch.py --base data\pitch_v04.json --facts data\facts_pitch_placementhub_v05.json --notes-file data\notes_pitch_v05.txt --slides 19-21 --out data\pitch_v05_kimi.json --ask

New slide types: `roadmap` (timeline phases) and `table` (templates; a value written as `[ ]` is drawn as a dashed blank to fill in).
v05 is built with `investment\docs\Pitch Deck\build_v05.js` (logo colours, logo on title, closing and footer):

    node build_v05.js data\pitch_v05_final.json v05

## Redraft an email or letter (redraft_text.py)

Put the draft in `input\` (.txt .md .docx .pdf), then:

    python redraft_text.py --input my_draft.txt --ask
    python redraft_text.py --input my_draft.txt --audience "college TPOs" --tone friendly --length shorter --versions 3 --notes "Make the asks clearer" --ask

Kimi keeps every fact (dates, amounts, links, placeholders) and gives 1 to 3 alternative versions. Results: `output\drafts\<name>_<HH-MM>.txt` (never overwritten); raw reply in `data\`. Numbers that are not in your draft are flagged with [CHECK: ...].

## Which NVIDIA key is used

If you do not pass `--key-file`, every script now picks a random `keyN.json` from `keys_dir` (config.json -> nvidia) on each run and prints which one it used. If none is found it falls back to `default_key_file`. Pass `--key-file <file.json>` to force one key. The 503 'NVIDIA busy' error is the free endpoint's shared queue; rerunning (a new random key) often works.


## Choosing the AI: --provider nvidia|deepseek

Add `--provider deepseek` to any script to use your DeepSeek key (`deepseek.json` in the keys folder; URL and model come from that file, or from `config.json` -> `deepseek` -> `model`). With no flag, or `--provider nvidia`, most scripts use Kimi on NVIDIA with a random key.

**Exception — `make_design_poster.py`:** with `--ask` and no `--provider` / `--key-file`, it randomly uses **DeepSeek or Kimi** for text briefs (so you can compare). Poster-image redesigns stay on Kimi, because DeepSeek is text-only. Force one side with `--provider deepseek`, `--provider nvidia` (Kimi, random NVIDIA key), or `--key-file`.

    python make_design_poster.py --input brief.txt --ask
    python make_design_poster.py --input brief.txt --provider nvidia --ask
    python make_design_poster.py --input brief.txt --provider deepseek --ask
    python make_design_poster.py --input poster.png --mode redesign --ask
    python redraft_text.py --input my_draft.txt --provider deepseek --ask
    python revise_pitch.py --base data\pitch_v05_final.json --facts data\facts.json --provider deepseek --ask

## Styled Word document from text (make_doc.py)
```
python make_doc.py --input "Subject GPT Guru – An AI Problem-So.txt"
python make_doc.py --input letter.txt --brand internsafar --font Georgia --size 11 --out output\docs\letter.docx
```
No API call. The text is analysed locally and each part gets a real Word style: Subject line -> kicker + title with accent rule, "Dear ..." salutation, `-` / `1.` lists -> real Word bullets/numbering, short standalone lines -> Heading 1 with accent bar, comma lists of topics -> highlighted callout, "Warm regards," + names -> signature block, URLs/e-mails -> clickable links. The header has the brand logo; the footer has the website and Page X of Y.
| Option | What it does |
|---|---|
| `--input <file>` | `.txt` `.md` `.docx`; a bare name is looked up in `input\` |
| `--brand name` | Colours, font and logo from `config.json` -> `brands` |
| `--font "..."`, `--size N` | Override the brand font; body size in pt (default 10.5) |
| `--out <file.docx>` | Output (default `output\docs\<input name>.docx`) |

### Composed layouts (new)
Posters are no longer one fixed template. Kimi / DeepSeek reads the content and returns an ordered list of sections plus a header style and a theme, so a contest, a workshop and a results post come out looking different. Sections: `text`, `steps`, `prize`, `facts`, `cards`, `stats`, `chips`, `pill`, `cta`, `contact`, `qr`, `photo`. Headers: `banner`, `centered`, `left`. Themes: `light`, `sunny`, `dark`. Drawing code is in `poster_compose.py`; text is never clipped, boxes grow and the whole stack scales to fit.
After each `--ask` run a **content check** prints how many of the brief's key words are on the poster and lists any numbers / links that are missing. To change the look without an API call, edit `design.theme` / `design.header` / `sections` in the saved `data\design_poster_*.json` and redraw with `--from-json`. Older saved JSON files (without `sections`) still redraw with the old layouts.



### Ready-made pictures, reference posters and the overnight Kimi runner (new)

- `image` section: `{"type": "image", "name": "cadra_wordmark" | "cadra_badge" | "cadra_terminal" | "cadra_header", "width": "0.5"}` or `{"type": "image", "path": "some.png"}`. Names map to files in `data\_cache\` (`ASSETS` in `poster_compose.py`). `width` is a share of the content width. `cadra_badge` is not placed in the list: it is drawn on the corner of the banner, or on `cadra_wordmark`. Header `none` draws no title (use it with `cadra_wordmark`, which is the original two-colour CadraThon title with its tagline).
- `--ref <picture>` (repeatable) in `make_design_poster.py`: extra pictures sent to Kimi after the `--input` picture, in the order given. Use it with a text prompt in `--mode new`.
- The prompts for the CadraThon design are in `prompts\` (`cadrathon_A_purple.txt`, `_B_dark.txt`, `_C_light.txt`, plus `cadrathon_common.txt` with the shared brief). The names of the ready-made pictures in a prompt (or in `--notes`) make the script tell Kimi that those sections exist.
- `retry_kimi.py` runs the three prompts in parallel and keeps trying until Kimi answers (free model check, then one design request, then a wait). Log: `logs\retry_kimi.log`. Environment variables `KIMI_TIMEOUT` and `KIMI_ATTEMPTS` override the wait per reply and the tries per request.
- Mac copy: see `README_MAC.md`; `config.mac.json` becomes `config.json` in `output\KimiStudio_Mac.zip`; outside files are copied into `shared\`.
