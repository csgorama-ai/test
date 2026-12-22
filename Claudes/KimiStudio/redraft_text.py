r"""Ask Kimi (NVIDIA) to redraft an email, letter, announcement or any short text.

    python redraft_text.py --input input\my_draft.txt --ask
    python redraft_text.py --input input\my_draft.docx --audience "college TPOs" --tone warm --length shorter --ask
    python redraft_text.py --input input\my_draft.txt --notes "Make the asks clearer" --versions 2 --ask

Reads the draft from --input (.txt .md .docx .pdf) and gives Kimi your instructions. Kimi must keep every fact
(dates, amounts, names, links, numbers) exactly as written and may not add new ones. Results go to output\drafts
as <name>_<HH-MM>.txt (never overwritten); the raw reply is kept in data\.
"""
import argparse, json, os, re, sys, time
import kimi_config as cfg
import kimi_common as kc


def build_prompt(draft, a):
    return f"""You are an experienced writer who drafts outreach emails and announcements for an education-technology company in India.

Redraft the DRAFT below. Give {a.versions} alternative version(s), each with a different angle or structure, so the author can compare.

Instructions:
- Audience: {a.audience}
- Tone: {a.tone}
- Length: {a.length} (compared with the draft)
- Purpose: {a.purpose or 'keep the purpose of the draft'}
{('- Extra notes: ' + a.notes) if a.notes else ''}

STRICT RULES:
- Keep every fact exactly as written: names, dates, amounts, numbers, links, placeholders such as [Insert link ...]. Do not invent facts, prices, deadlines, partners or promises.
- Keep the greeting and sign-off style of the draft unless the notes say otherwise.
- Plain English, no hype words. Short paragraphs. Make the specific asks easy to find.
- Do not use em dashes.

DRAFT:
\"\"\"
{draft}
\"\"\"

Return ONLY a JSON object, no markdown:
{{"summary": "2-3 short points: what you changed and why",
  "versions": [{{"label": "short name of the angle", "subject": "email subject, or empty if not an email", "body": "full text with \\n for line breaks"}}]}}"""


def numbers_in(t):
    found = {re.sub(r"[\s,]", "", m) for m in re.findall(r"₹?\s?\d[\d,]*(?:\.\d+)?", t)}
    return {n for n in found if not (n.isdigit() and int(n) <= 12)}   # list numbering is fine


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="draft file (.txt .md .docx .pdf); a bare name is looked up in the input folder")
    ap.add_argument("--audience", default="college principals, TPOs and faculty")
    ap.add_argument("--tone", default="warm, professional, concise")
    ap.add_argument("--length", default="similar", choices=["shorter", "similar", "longer"])
    ap.add_argument("--purpose", default="")
    ap.add_argument("--notes", default="", help="extra instructions")
    ap.add_argument("--versions", type=int, default=2, help="how many alternative drafts (1-3)")
    ap.add_argument("--out", help="output file (default output\\drafts\\<input name>_<HH-MM>.txt)")
    ap.add_argument("--ask", action="store_true"); ap.add_argument("--key-file")
    a = ap.parse_args(); a.versions = max(1, min(3, a.versions))
    path = a.input if os.path.exists(a.input) else os.path.join(cfg.folder("input_dir"), a.input)
    draft = kc.read_input(path)["text"]
    if not draft: sys.exit("The input has no text.")
    if not a.ask: sys.exit("Add --ask to call Kimi")
    spec, _ = kc.ask_json(build_prompt(draft, a), kc.read_key(cfg.key_file(a.key_file)), max_tokens=6000, temperature=0.6, timeout=420, attempts=3)
    stamp = time.strftime("%H-%M"); base = os.path.splitext(os.path.basename(path))[0]
    with open(cfg.saved_json(f"draft_{base}_{stamp}.json"), "w", encoding="utf8") as f: json.dump(spec, f, indent=2, ensure_ascii=False)
    out = a.out or os.path.join(cfg.folder("output_drafts"), f"{base}_{stamp}.txt")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    allowed = numbers_in(draft); parts = [f"WHAT CHANGED\n{spec.get('summary', '')}\n"]
    for i, v in enumerate(spec.get("versions", []), 1):
        body = v.get("body", ""); extra = sorted(numbers_in(body + v.get("subject", "")) - allowed)
        parts.append(f"{'=' * 70}\nVERSION {i}: {v.get('label', '')}\n{'=' * 70}")
        if v.get("subject"): parts.append(f"Subject: {v['subject']}\n")
        parts.append(body + (f"\n\n[CHECK: numbers not in your draft: {', '.join(extra)}]" if extra else "") + "\n")
    with open(out, "w", encoding="utf8") as f: f.write("\n".join(parts))
    print("Saved", out)


if __name__ == "__main__":
    main()



