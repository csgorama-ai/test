"""Trivial wording changes per WhatsApp message (user 2026-12-26).

Every recipient gets the same message with 3-5 TRIVIAL edits (a synonym, a small reorder, punctuation), so no two
messages are byte-identical. DeepSeek makes the edits; this module checks them and falls back to the original text
when anything important changed. Key: Twitter_Campaigns/shared/keysai/deepseek_key.json (never printed).

Checks (all must pass, else the original is used):
- the first line (title) and the "Dear ..." greeting line are unchanged
- every link, email, number and amount (₹10,000, 150+, 2027 ...) is still there, same count
- the *bold* markers are unchanged (same number of '*')
- only characters the browser can type (no emoji outside the basic range)
- length within 6 % of the original; similarity 0.90 - 0.995 (some change, but small)
"""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

KEY = Path("/Volumes/Seagate/Claudes/Twitter_Campaigns/shared/keysai/deepseek_key.json")
PROMPT = (
    "Below is a WhatsApp message. Make 3 to 5 TRIVIAL edits, spread over different sentences, so the wording is very slightly different, for example: "
    "replace one or two ordinary words with a synonym, swap the order of two short phrases, or change a comma to a "
    "dash. The meaning, tone and length must stay the same.\n"
    "Do NOT change: the first line, the line starting with 'Dear', any link, email address, number, amount, date, "
    "name, the words between * * (bold), the line breaks and the bullet points.\n"
    "Return ONLY the full edited message, nothing else.\n\n---\n{msg}\n---"
)
FIXED_RE = re.compile(r"https?://\S+|[\w.+-]+@[\w-]+\.[\w.]+|₹\s?[\d,]+|\d[\d,]*\+?")


def _fixed(text: str) -> list[str]:
    return sorted(FIXED_RE.findall(text))


def problem(orig: str, new: str) -> str:
    """'' when the variation is acceptable, else the reason."""
    if not new.strip():
        return "empty reply"
    o, n = orig.strip().split("\n"), new.strip().split("\n")
    if o[0].strip() != n[0].strip():
        return "first line changed"
    og = next((l for l in o if l.startswith("Dear")), None)
    ng = next((l for l in n if l.startswith("Dear")), None)
    if og != ng:
        return "greeting changed"
    if _fixed(orig) != _fixed(new):
        return "a link, email, number or amount changed"
    if orig.count("*") != new.count("*"):
        return "bold markers changed"
    if any(ord(ch) > 0xFFFF for ch in new):
        return "characters the browser cannot type"
    if abs(len(new) - len(orig)) > 0.06 * len(orig):
        return f"length changed too much ({len(orig)} -> {len(new)})"
    r = difflib.SequenceMatcher(None, orig, new).ratio()
    if r > 0.995:
        return "no real change"
    if r < 0.90:
        return f"changed too much (similarity {r:.3f})"
    return ""


def vary(text: str) -> tuple[str, str]:
    """(text to send, what happened). Never raises; the original text is the fallback."""
    try:
        from openai import OpenAI
        d = json.loads(KEY.read_text(encoding="utf-8-sig"))
        client = OpenAI(api_key=d["api_key"].strip(), base_url=(d.get("base_url") or "https://api.deepseek.com/v1").strip(),
                        timeout=60, max_retries=0)
    except Exception as e:  # noqa: BLE001
        return text, f"original text (DeepSeek not available: {str(e)[:80]})"
    last = ""
    for _ in range(2):                                   # one retry, then the original
        try:
            r = client.chat.completions.create(model=(d.get("model") or "deepseek-chat").strip(), temperature=0.7,
                                               max_tokens=1200, messages=[{"role": "user", "content": PROMPT.format(msg=text)}])
            new = (r.choices[0].message.content or "").strip().strip("-").strip()
            new = re.sub(r"\n{3,}", "\n\n", new)
        except Exception as e:  # noqa: BLE001
            last = f"DeepSeek error: {str(e)[:80]}"
            continue
        last = problem(text, new)
        if not last:
            ratio = difflib.SequenceMatcher(None, text, new).ratio()
            return new, f"varied by DeepSeek (similarity {ratio:.3f})"
    return text, f"original text ({last})"


def changes(orig: str, new: str) -> list[str]:
    """Word-level differences, for checking by hand."""
    a, b = orig.split(), new.split()
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag != "equal":
            out.append(f"{' '.join(a[i1:i2]) or '-'}  ->  {' '.join(b[j1:j2]) or '-'}")
    return out


if __name__ == "__main__":                              # python3 vary_message.py  (shows 3 sample variations)
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    import send_posters as S
    base, _ = S.message_for({"name": "Aditya Kumar", "college": "IIIT Una"})
    import time
    for i in range(3):
        if i:
            time.sleep(10)                         # human pace between API calls
        t, info = vary(base)
        print(f"--- sample {i + 1}: {info}")
        for c in changes(base, t):
            print("   ", c)
