"""Ask Kimi (NVIDIA) to revise an investor pitch deck's story and content, not only its look.

    python revise_pitch.py --input "...\\PlacementHub Pitch Deck v02.pptx" --facts data\\facts_pitch_placementhub.json --ask
    python revise_pitch.py --check data\\pitch_v03_kimi.json --facts data\\facts_pitch_placementhub.json    (check numbers only, free)

Kimi gets the text of every slide of the existing deck plus a facts file (the only numbers, dates and claims it may use)
and returns JSON in a fixed set of slide types. A separate builder draws the slides (for PlacementHub:
investment\\docs\\Pitch Deck\\build_v03_kimi.js). After the reply, every number in it is checked against the deck and the
facts; anything Kimi invented is listed so it can be fixed before the deck is drawn.
"""
import argparse, json, os, re, sys
import kimi_config as cfg
import kimi_common as kc

TYPES = """Slide types (use ONLY these; keep every text within the word limits, because it goes inside fixed boxes):
{"type":"title","title":"max 9 words","subtitle":"max 18 words","line":"e.g. Name · Pre-seed · India · Month Year"}
{"type":"summary","eyebrow":"1-2 words","title":"max 7 words","points":[4-5 x {"label":"1-3 words","text":"max 22 words"}]}
{"type":"cards","eyebrow":str,"title":"max 8 words","lead":"max 20 words","items":[3 x {"title":"max 5 words","text":"max 24 words"}],"takeaway":"max 18 words"}
{"type":"statement","eyebrow":str,"title":"max 6 words","statement":"max 26 words","support":"max 26 words","columns":[3 x {"title":"max 3 words","text":"max 18 words"}]}
{"type":"compare","eyebrow":str,"title":"max 6 words","left":{"title":"max 4 words","points":[4 x "max 10 words"]},"right":{"title":"max 4 words","points":[4 x "max 10 words"]},"takeaway":"max 18 words"}
{"type":"lists","eyebrow":str,"title":"max 7 words","lead":"max 20 words","cols":[4 x {"title":"max 3 words","items":[3-4 x "max 5 words"]}]}
{"type":"screens","eyebrow":str,"title":"max 6 words","captions":[4 x "max 6 words"],"takeaway":"max 18 words"}   (shows the 4 product screenshots, in this order: dashboard, placement workflow, employer portal, alumni engagement)
{"type":"stats","eyebrow":str,"title":"max 7 words","stats":[4 x {"value":"short","label":"max 3 words","text":"max 14 words"}],"takeaway":"max 18 words"}
{"type":"funnel","eyebrow":str,"title":"max 8 words","lead":"max 26 words","steps":[5 x {"title":"max 3 words","text":"max 16 words"}],"takeaway":"max 20 words"}
{"type":"numbered","eyebrow":str,"title":"max 7 words","lead":"max 20 words","items":[3-5 x {"title":"max 5 words","text":"max 18 words"}],"takeaway":"max 18 words"}
{"type":"checklist","eyebrow":str,"title":"max 6 words","done":[3-6 x "max 16 words"],"next":[2-3 x "max 16 words"]}
{"type":"milestones","eyebrow":str,"title":"max 6 words","lead":"max 18 words","items":[3 x {"value":"short","label":"1-2 words","text":"max 14 words"}],"takeaway":"max 18 words"}
{"type":"process","eyebrow":str,"title":"max 6 words","steps":[5 x {"title":"1 word","text":"max 12 words"}],"note":"max 26 words"}
{"type":"ask","eyebrow":str,"title":"max 6 words","amount":"from the facts","round":"from the facts","goal":"max 22 words","uses":[4 x {"label":"max 3 words","pct":number from the facts,"text":"max 12 words"}]}
{"type":"team","eyebrow":str,"title":"max 6 words","name":str,"role":str,"summary":"max 22 words","left":{"title":"max 4 words","points":[3 x "max 16 words"]},"right":{"title":"max 4 words","points":[3 x "max 16 words"]}}
{"type":"closing","title":"max 4 words","line":"max 20 words","next_steps":[3 x "max 10 words"]}
{"type":"roadmap","eyebrow":str,"title":"max 6 words","phases":[4-5 x {"when":"max 4 words","items":[2-3 x "max 9 words"]}],"takeaway":"max 18 words"}
{"type":"table","eyebrow":str,"title":"max 7 words","lead":"max 22 words","columns":[2-5 x "max 3 words" (first column is the row label)],"rows":[3-7 x {"label":"max 7 words","cells":[one per remaining column: a short value from the facts, or exactly "[ ]" for a blank the founder fills in]}],"note":"max 24 words","takeaway":"max 18 words"}   (use for templates, unit economics and financial plans)"""


def build_update_prompt(spec, facts, notes, n_min, n_max):
    slides = json.dumps(spec.get("slides", []), ensure_ascii=False, indent=1)
    return f"""You are a seasoned startup advisor who has reviewed hundreds of pre-seed decks for investors in India and abroad.

Below is the CURRENT DECK as JSON (one object per slide) and a FACTS file. Produce the next version of the deck.
It is shared as a PDF and read without the founder presenting: every slide must make its point on its own.
The deck must stay MINIMALIST: short text, no repetition, nothing that is not relevant to an investor.

FOUNDER'S REQUESTS FOR THIS VERSION:
{notes}

STRICT RULES:
- Use only the numbers, dates, names and claims in the FACTS and the CURRENT DECK. Do not invent numbers, customers,
  revenue, projections, CAC values, growth rates or partnerships. Where the facts say TEMPLATE, write the value exactly as [ ].
- All money in US dollars. The raise is exactly the facts "amount"; the market is exactly the facts market figure.
- Use-of-funds percentages must stay exactly as in the facts.
- Keep slides that already work; change only what the requests and the rules need. Plain English, no hype words.
- {n_min} to {n_max} slides. Start with "title", end with "closing". Use "summary", "funnel", "ask" and "team" once each.

FACTS:
{json.dumps(facts, ensure_ascii=False, indent=1)}

CURRENT DECK:
{slides}

Return ONLY a JSON object, no markdown:
{{"changes": [4-8 short points: what you changed and why],
  "slides": [ ...slides... ]}}

{TYPES}"""


def build_prompt(deck_text, facts, notes, n_min, n_max):
    return f"""You are a seasoned startup advisor who has reviewed hundreds of pre-seed decks for Indian investors.

Below is the text of every slide of an existing pitch deck. Revise the deck's STORY and CONTENT, not only its look.
It will be shared as a PDF through a link and read by investors on their own, without the founder presenting, so every
slide must make its point on its own: a clear title that states the point, short supporting text, and a one-line takeaway.

What to improve:
- A clear narrative: problem -> why now -> solution -> product -> how we win users -> traction -> market -> business model -> plan -> ask -> team.
- Add an early "at a glance" summary slide for readers who only skim.
- Make the go-to-market concrete. Explain clearly that we onboard colleges and students through our competition platform
  (free inter-college competitions such as BIZATHON) and then convert them into real PlacementHub users. Give this its own
  slide using the "funnel" type, and refer to it in the summary, traction and plan.
- Sharpen the problem and the differentiation; remove repetition and generic phrases; keep it honest and specific.
- Keep the stage honest: pre-revenue, early validation.

STRICT RULES:
- Use only the numbers, dates, names and claims in the FACTS and the EXISTING DECK. Do not invent numbers, customers,
  revenue, growth rates or partnerships. If a number is not there, use words instead.
- Market figures, use-of-funds percentages, the amount raised and the six-month milestones must stay exactly as in the facts.
- Plain, confident English for Indian investors. No hype words ("revolutionary", "disruptive", "game-changing").
- {n_min} to {n_max} slides. Start with "title", end with "closing". Use "funnel", "summary", "ask" and "team" once each.

FACTS (the only source of truth besides the existing deck):
{json.dumps(facts, ensure_ascii=False, indent=1)}

EXISTING DECK:
{deck_text}

{('NOTES FROM THE FOUNDER:' + chr(10) + notes) if notes else ''}

Return ONLY a JSON object, no markdown:
{{"changes": [5-8 short points: what you changed in the story and why],
  "slides": [ ...slides... ]}}

{TYPES}"""


# ---------------------------------------------------------------- number check
NUM = re.compile(r"(?<![\w])(?:₹\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|cr|crore|lakh|l|k|m|x|\+)?", re.I)


def norm(s):
    return re.sub(r"[\s,₹$~]", "", s.lower()).rstrip("+")


def numbers_in(text):
    return {norm(m.group(0)) for m in NUM.finditer(text) if re.search(r"\d", m.group(0))}


def check_numbers(spec, allowed_text):
    allowed = numbers_in(allowed_text) | {str(i) for i in range(0, 13)}   # small counts and slide numbers are fine
    found = []
    def walk(x, where):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in ("type", "pct"): walk(v, where)
        elif isinstance(x, list):
            for v in x: walk(v, where)
        elif isinstance(x, str):
            for n in numbers_in(x):
                if n not in allowed: found.append((where, n, x))
    for i, s in enumerate(spec.get("slides", []), start=1): walk(s, f"slide {i} ({s.get('type')})")
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="existing deck (.pptx)")
    ap.add_argument("--base", help="instead of --input: an earlier content JSON (e.g. data\\pitch_v04.json) for Kimi to revise")
    ap.add_argument("--notes-file", help="read --notes from a text file")
    ap.add_argument("--facts", required=True, help="facts JSON: the only numbers and claims Kimi may use")
    ap.add_argument("--notes", default="", help="extra instructions")
    ap.add_argument("--slides", default="15-18", help="range, e.g. 15-18")
    ap.add_argument("--out", default=cfg.saved_json("pitch_v03_kimi.json"))
    ap.add_argument("--ask", action="store_true"); ap.add_argument("--key-file")
    ap.add_argument("--check", help="only check the numbers in a saved reply")
    a = ap.parse_args()
    facts = kc.read_facts(a.facts)
    if a.notes_file: a.notes = open(a.notes_file, encoding="utf8").read().strip()
    if a.check:
        spec = json.load(open(a.check, encoding="utf8")); deck_text = spec.get("_meta", {}).get("source_text", "")
    elif a.base:
        if os.path.exists(a.out): sys.exit(f"{a.out} already exists; not overwriting. Use --out for a new name.")
        base = json.load(open(a.base, encoding="utf8"))
        deck_text = base.get("_meta", {}).get("source_text", "") + "\n" + json.dumps(base.get("slides", []), ensure_ascii=False)
        if not a.ask: sys.exit("Add --ask to call Kimi (or --check to check a saved reply)")
        lo, hi = (int(x) for x in a.slides.split("-"))
        spec, _ = kc.ask_json(build_update_prompt(base, facts, a.notes, lo, hi), kc.read_key(cfg.key_file(a.key_file)), max_tokens=14000, temperature=0.3, timeout=600, attempts=3)
        spec["_meta"] = {"base": os.path.basename(a.base), "facts": os.path.basename(a.facts), "model": cfg.MODEL, "source_text": deck_text, "notes": a.notes}
        with open(a.out, "w", encoding="utf8") as f: json.dump(spec, f, indent=2, ensure_ascii=False)
        print("Saved", a.out)
    else:
        if not a.input: sys.exit("Give --input <deck.pptx>")
        inp = kc.read_input(a.input); deck_text = inp["text"]
        if not a.ask: sys.exit("Add --ask to call Kimi (or --check to check a saved reply)")
        lo, hi = (int(x) for x in a.slides.split("-"))
        spec, _ = kc.ask_json(build_prompt(deck_text, facts, a.notes, lo, hi), kc.read_key(cfg.key_file(a.key_file)), max_tokens=9000, temperature=0.4, timeout=420, attempts=3)   # a full deck is a long reply
        spec["_meta"] = {"input": os.path.basename(a.input), "facts": os.path.basename(a.facts), "model": cfg.MODEL, "source_text": deck_text}
        if os.path.exists(a.out): sys.exit(f"{a.out} already exists; not overwriting. Use --out for a new name.")
        with open(a.out, "w", encoding="utf8") as f: json.dump(spec, f, indent=2, ensure_ascii=False)
        print("Saved", a.out)
    print(f"Slides: {len(spec.get('slides', []))}  ->  " + ", ".join(s.get("type", "?") for s in spec.get("slides", [])))
    bad = check_numbers(spec, deck_text + "\n" + json.dumps(facts, ensure_ascii=False))
    print("Numbers not found in the deck or the facts:", "none" if not bad else "")
    for where, n, x in bad: print(f"  {where}: '{n}' in: {x[:110]}")


if __name__ == "__main__":
    main()
