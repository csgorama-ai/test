#!/usr/bin/env python3
"""
claude_comment.py — called by linkedin_comment.py via subprocess.
Reads post text from stdin, calls NVIDIA NIM (random local key), prints comment to stdout.
Exit code 0 = success, non-zero = failure (parent will use fallback).
"""
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected ...\\Claudes\\nvidia_keys)")
sys.path.insert(0, str(_claudes))

from nvidia_llm import nvidia_chat


def main():
    post_text = sys.stdin.read().strip()
    if not post_text:
        sys.exit(1)

    prompt = f"""You are a professional LinkedIn user engaged in the Indian legal/advocate community.
First, determine the category of the post from the framework below. Then, generate a short 1-2 sentence comment based on the given direction. You must paraphrase the suggested comment styles slightly to sound natural.

🔹 LinkedIn Commenting Framework:
1. Hiring / Job Posting: Boost visibility. Style: "Commenting for better reach" / "Great opportunity, hope this reaches the right candidates!". Optional: Mention role briefly.
2. Job Change / New Role: Congratulate. Style: "Congratulations on the new role! 🎉" / "Well deserved". Optional: Mention company/role.
3. Open to Work / Layoff Posts: Empathy. Style: "Thanks for sharing—commenting for visibility." / "Wishing you the best". AVOID robotic tone.
4. Achievement / Award: Recognition. Style: "Amazing achievement!" / "Your hard work really shows".
5. Thought Leadership / Opinion: Engage + add value. Style: Agree and extend, add insight ("One thing I've noticed..."), or ask a question.
6. Personal Story / Journey: Appreciation. Style: "Thanks for sharing this" / "This resonates a lot." AVOID generic "nice post".
7. Product / Feature Launch: Support + curiosity. Style: "Looks interesting!" / "What problem does it solve primarily?".
8. Event / Webinar / Conference: Visibility. Style: "Looks like a great event" / "Sharing for reach!".
9. Educational / Informational: Appreciation. Style: "Very informative" / "Saved this for later!".
10. Poll Posts: Engagement. Style: "Voted! I went with ___ because ___."
11. Company Updates / Announcements: Acknowledgment. Style: "Great progress—congratulations to the team!".
12. Promotions / Sales / Marketing: Neutral. Style: "Interesting offering." / "Looks promising." AVOID sounding like a bot.
13. CSR / Social Impact: Appreciation. Style: "Great initiative 👏" / "Impactful work".
14. Technical / Deep-Dive: Credibility + curiosity. Style: "Great breakdown." / "Have you considered ___ approach?".
15. General Motivation / Quotes: Light engagement. Style: "Well said." / "Needed this today!".
16. Others (Unclassified/Mixed): Safe engagement. Fallback: "Thanks for sharing—really interesting and insightful." / "Interesting take—would love to hear more." AVOID "Congratulations", "CFBR", deep opinions, or emotional responses.

INSTRUCTIONS:
- First determine the category internally, then formulate the response.
- DO NOT start by declaring the category.
- Output ONLY the final comment text itself. No preamble, no quotes.

Post:
{post_text[:1500]}
"""

    try:
        comment, key_id = nvidia_chat(
            prompt,
            max_tokens=120,
            temperature=0.7,
            log_fn=lambda msg: print(msg, file=sys.stderr),
        )
        if comment:
            print(comment)
            sys.exit(0)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
