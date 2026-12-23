"""Offline, rule-based analysis. No network, no API keys.

It is a fast baseline: it finds requests, commitments and decisions by phrasing.
For real summaries use the LLM backend (see llm.py).
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

from .models import ActionItem, Digest, Message

REQUEST = re.compile(
    r"\b(can|could|would|will) you\b|\bplease\b|\bneed(s)? (you )?to\b|\bmake sure\b|"
    r"\bdon'?t forget\b|\bremind me\b|\bkindly\b|\bwe (should|must|need to)\b",
    re.I,
)
COMMIT = re.compile(
    r"\bI(?:'ll| will|'m going to| am going to| can take| shall)\b|\blet me\b|"
    r"\bI(?:'ve| have) got (it|this)\b|\bon it\b",
    re.I,
)
EXPLICIT = re.compile(r"\b(todo|to-do|action item|follow[- ]?up|deadline|due (by|on|date))\b", re.I)
DECISION = re.compile(
    r"\b(decided|agreed|approved|confirmed|sign(ed)?[- ]off|let'?s go with|we'?ll go with|final(ly)?|go ahead)\b",
    re.I,
)
SKIP = re.compile(r"^(thanks|thank you|ok|okay|sure|great|cool|got it|noted)\b[.! ]*$", re.I)
STOP = set(
    "the a an and or but to of in on at for with is are was were be been it this that i you we they he she "
    "my your our their me him her them as by from not no yes ok okay so if then do does did have has had "
    "will would can could should just also all any more some what when where who how there here about "
    "please thanks thank get got let lets like going need one two".split()
)
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def parse_due(sentence: str, base: date) -> str:
    s = sentence.lower()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        return m.group(0)
    if re.search(r"\b(today|eod|end of (the )?day|tonight)\b", s):
        return base.isoformat()
    if "tomorrow" in s:
        return (base + timedelta(days=1)).isoformat()
    if re.search(r"\bnext week\b", s):
        return (base + timedelta(days=7)).isoformat()
    for i, wd in enumerate(WEEKDAYS):
        if re.search(rf"\b{wd}\b", s):
            delta = (i - base.weekday()) % 7 or 7
            return (base + timedelta(days=delta)).isoformat()
    m = re.search(r"\bby (end of (the )?(week|month)|eow|eom)\b", s)
    return m.group(0)[3:] if m else ""


def _guess_owner(sentence: str, msg: Message, participants: list[str], kind: str) -> tuple[str, str]:
    if kind == "commit":
        return msg.sender, "high"
    low = sentence.lower()
    for p in participants:
        first = p.split()[0].lower() if p else ""
        if first and p != msg.sender and (f"@{first}" in low or re.match(rf"^{re.escape(first)}\b", low)):
            return p, "high"
    others = [p for p in participants if p != msg.sender]
    if len(others) == 1:
        return others[0], "medium"
    return "Unassigned", "low"


def extract_action_items(msgs: list[Message]) -> list[ActionItem]:
    participants = sorted({m.sender for m in msgs})
    items: list[ActionItem] = []
    seen: set[str] = set()
    for m in msgs:
        if m.deleted:
            continue
        for s in _sentences(m.text):
            if len(s) < 12 or SKIP.match(s):
                continue
            kind = None
            if COMMIT.search(s):
                kind = "commit"
            elif REQUEST.search(s) or EXPLICIT.search(s):
                kind = "request"
            if not kind:
                continue
            key = re.sub(r"\W+", " ", s.lower()).strip()
            if key in seen:
                continue
            seen.add(key)
            owner, conf = _guess_owner(s, m, participants, kind)
            items.append(
                ActionItem(
                    task=s,
                    owner=owner,
                    due=parse_due(s, m.local().date()),
                    source_message_id=m.id,
                    source_time=m.local().strftime("%Y-%m-%d %H:%M IST"),
                    source_sender=m.sender,
                    confidence=conf,
                    status_note="Not tracked in heuristic mode",
                    raised_on=m.local().date().isoformat(),
                )
            )
    return items


def _keywords(msgs: list[Message], n: int = 8) -> list[str]:
    c: Counter = Counter()
    for m in msgs:
        for w in re.findall(r"[A-Za-z][A-Za-z\-']{3,}", m.text.lower()):
            if w not in STOP:
                c[w] += 1
    return [w for w, k in c.most_common(n) if k > 1]


def analyse(msgs: list[Message], title: str) -> Digest:
    if not msgs:
        return Digest(title, "n/a", 0, [], "No messages in the selected range.")
    participants = sorted({m.sender for m in msgs})
    counts = Counter(m.sender for m in msgs)
    first, last = msgs[0].local(), msgs[-1].local()
    days = Counter(m.local().date() for m in msgs)
    busiest, busiest_n = days.most_common(1)[0]
    kws = _keywords(msgs)

    summary = (
        f"{len(msgs)} messages between {', '.join(participants)} from "
        f"{first:%Y-%m-%d} to {last:%Y-%m-%d} (IST) across {len(days)} active day(s). "
        f"Most active day: {busiest} ({busiest_n} messages). "
        + ("Recurring terms: " + ", ".join(kws) + "." if kws else "")
    )
    key_points = [f"{n}: {c} message(s)" for n, c in counts.most_common()]

    decisions = [
        f"[{m.local():%Y-%m-%d}] {m.sender}: {s}"
        for m in msgs
        for s in _sentences(m.text)
        if DECISION.search(s) and len(s) > 15 and not s.endswith("?")
    ]

    open_q = []
    for i, m in enumerate(msgs):
        if "?" in m.text and not any(n.sender != m.sender for n in msgs[i + 1 :]):
            open_q.append(f"[{m.local():%Y-%m-%d}] {m.sender}: {m.text[:200]}")

    return Digest(
        title=title,
        period=f"{first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} IST",
        message_count=len(msgs),
        participants=participants,
        summary=summary,
        key_points=key_points,
        decisions=decisions[:20],
        open_questions=open_q[:20],
        action_items=extract_action_items(msgs),
        method="heuristic",
        notes=[
            "Heuristic mode: statistics and phrase matching only, not a semantic summary. "
            "Use --llm for a written summary. Review every action item and owner."
        ],
    )
