"""Optional LLM backend (Anthropic or OpenAI) using only the standard library.

Transcript text is sent to the provider you choose. Only use it if your
conversation data is allowed to leave your machine.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date

from .models import ACTIVE, STATUSES, ActionItem, Digest, Message

CHUNK_CHARS = 40_000

OPENAI_COMPATIBLE = {
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions"),
    "deepseek": ("DEEPSEEK_API_KEY", "https://api.deepseek.com/chat/completions"),
}

SYSTEM = (
    "You analyse a chat transcript between colleagues. Each line is '[message_id] YYYY-MM-DD HH:MM sender: text' (IST). "
    "Reply with ONLY a JSON object: "
    '{"summary": str, "key_points": [str], "decisions": [str], "open_questions": [str], '
    '"action_items": [{"topic": str, "task": str, "owner": str, "due": str, '
    '"status": "open|in_progress|blocked|done|cancelled|unclear", "status_note": str, '
    '"message_id": str, "status_message_id": str, "confidence": "low|medium|high"}], '
    '"updates": [{"ref": str, "status": str, "status_note": str, "status_message_id": str, "owner": str, "due": str}]}. '
    "Action item rules: "
    "(1) topic = ONE short sentence (max 20 words) saying what the discussion was about; "
    "actions from the same discussion share the same topic text. "
    "(2) task = a short imperative sentence naming the deliverable, not a copy of the chat message. "
    "One item per deliverable: merge duplicates and restatements (e.g. 'write a handover note' and 'give the note to X' "
    "are one item). If work is handed to someone else, keep ONE item with the new owner and say "
    "'Reassigned from <name>' in status_note. "
    "(3) status, judged from the LAST message that concerns the action: "
    "'done' = a message shows it was completed, sent, posted or confirmed; "
    "'in_progress' = the owner said they started or are working on it, or it is partly done; "
    "'blocked' = waiting on something outside the owner's control (a reply, a password, an approval, a decision); "
    "'cancelled' = dropped, no longer needed or superseded; "
    "'open' = asked for or agreed, no progress shown; 'unclear' = you cannot tell. "
    "(4) status_message_id = the [id] of the message that is the evidence for the status "
    "(the same as message_id when nothing happened after it). "
    "(5) status_note = max 12 words of evidence saying who did what, e.g. 'Shreekar: mails sent to all three colleges'. "
    "Do NOT put dates in status_note (they are added from the message ids) and never mention transcript 'parts'. "
    "If nothing happened after the request, say who asked and that no progress was reported. "
    "(6) due = YYYY-MM-DD only when a deadline or day is stated or clearly implied, else ''. Resolve relative words "
    "against the timestamp of the message that says them: 'tomorrow' on 2026-12-01 = 2026-12-02; 'today'/'EOD' = same day; "
    "'Friday' = the next Friday; 'next week' = the following Monday. "
    "(7) owner = the person who must do it, written as in the transcript; 'Unassigned' if nobody is clear. Never invent owners. "
    "If several people share it, list their names separated by commas; never write 'all of you', 'team' or 'both'. "
    "(8) message_id = the [id] of the message that created the action. "
    "(9) Only real work items; skip greetings, chit-chat and plain acknowledgements. "
    "'updates' is only for earlier actions listed in the prompt; otherwise return []. Keep other fields concise."
)

CARRY = (
    "ACTIONS FROM EARLIER PARTS that are still active:\n{listing}\n\n"
    "If this part changes the status, owner or due date of any of them, add an entry to 'updates' with its ref and a "
    "status_message_id from this part. Do NOT repeat them in action_items; action_items is for NEW actions only.\n\n"
)

REDUCE = (
    "You are given summaries of consecutive parts of one long chat (earlier parts first) and the actions still pending "
    "at the end. Return ONLY JSON {\"summary\": str}: one coherent summary of at most 6 sentences that ends with what "
    "is still pending and who owns it."
)

_STATUS_ALIASES = {"closed": "done", "completed": "done", "complete": "done", "pending": "open", "todo": "open",
                   "inprogress": "in_progress", "ongoing": "in_progress", "waiting": "blocked", "on_hold": "blocked",
                   "dropped": "cancelled", "canceled": "cancelled"}

def _post(url: str, headers: dict, payload: dict) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LLM HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def _complete(provider: str, model: str, prompt: str) -> str:
    if provider == "anthropic":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise SystemExit("ANTHROPIC_API_KEY is not set.")
        d = _post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {"model": model, "max_tokens": 8192, "system": SYSTEM,
             "messages": [{"role": "user", "content": prompt}]},
        )
        return "".join(b.get("text", "") for b in d["content"])
    if provider in OPENAI_COMPATIBLE:
        env_name, url = OPENAI_COMPATIBLE[provider]
        keys = [os.environ[n] for n in (env_name, f"{env_name}_2") if os.environ.get(n)]
        if not keys:
            raise SystemExit(f"{env_name} is not set.")
        last = None
        for i, key in enumerate(keys):
            try:
                d = _post(
                    url,
                    {"Authorization": f"Bearer {key}"},
                    {"model": model, "response_format": {"type": "json_object"},
                     **({"max_tokens": 8192} if provider == "deepseek" else {}),  # DeepSeek defaults to 4096
                     "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]},
                )
                return d["choices"][0]["message"]["content"]
            except RuntimeError as e:  # fall back to the next key on auth/quota/rate errors
                last = e
                if not any(f"HTTP {c}" in str(e) for c in (401, 402, 403, 429)) or i == len(keys) - 1:
                    raise
                print(f"  key {i + 1} failed ({str(e)[:40]}); trying key {i + 2}", file=sys.stderr)
        raise last
    raise SystemExit(f"Unknown provider {provider!r}")


def _parse(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


def _render(msgs: list[Message]) -> list[str]:
    lines = [f"[{m.id}] {m.local():%Y-%m-%d %H:%M} {m.sender}: {m.text}" for m in msgs if not m.deleted and m.text]
    chunks, cur, size = [], [], 0
    for ln in lines:
        if size + len(ln) > CHUNK_CHARS and cur:
            chunks.append("\n".join(cur))
            cur, size = [], 0
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def _status(s) -> str:
    s = re.sub(r"[\s-]+", "_", str(s or "").strip().lower())
    s = _STATUS_ALIASES.get(s, _STATUS_ALIASES.get(s.replace("_", ""), s))
    return s if s in STATUSES else "unclear"


def _due(s) -> str:
    """Keep ISO dates; keep other non-empty text (e.g. 'end of week') as given."""
    s = str(s or "").strip()
    try:
        return date.fromisoformat(s[:10]).isoformat() if re.match(r"\d{4}-\d{2}-\d{2}", s) else s
    except ValueError:
        return s


def _owner(name, people: list[str]) -> str:
    """Map 'Sandeep' / 'sandeep jain' to the participant's full name; leave other names alone."""
    name = str(name or "").strip()
    if not name or name.lower() in ("unassigned", "unknown", "none", "n/a", "-"):
        return "Unassigned"
    for p in people:
        if p.lower() == name.lower():
            return p
    if " " not in name:
        hits = [p for p in people if p.split()[0].lower() == name.lower()]
        if len(hits) == 1:
            return hits[0]
    return name


def analyse(msgs: list[Message], title: str, provider: str, model: str) -> Digest:
    by_id = {m.id: m for m in msgs}
    people = sorted({m.sender for m in msgs})
    chunks = _render(msgs)

    # Earlier parts' active actions are passed forward so later parts update them instead of duplicating them.
    tracked: dict[str, dict] = {}
    parts = []
    for i, c in enumerate(chunks):
        if len(chunks) > 1:
            print(f"  analysing part {i + 1}/{len(chunks)}", file=sys.stderr)
        active = [{"ref": r, "task": a.get("task", ""), "owner": a.get("owner", ""), "status": _status(a.get("status")),
                   "due": a.get("due", "")} for r, a in tracked.items() if _status(a.get("status")) in ACTIVE]
        carry = CARRY.format(listing=json.dumps(active, ensure_ascii=False)) if active else ""
        p = _parse(_complete(provider, model, f"{carry}Transcript part {i + 1} of {len(chunks)} (times in IST):\n{c}"))
        parts.append(p)
        for u in p.get("updates") or []:
            a = tracked.get(str(u.get("ref", "")))
            if a is not None:
                a.update({k: u[k] for k in ("status", "status_note", "status_message_id", "owner", "due") if u.get(k)})
        for a in p.get("action_items") or []:
            tracked[f"A{len(tracked) + 1}"] = dict(a)

    if len(parts) == 1:
        summary = parts[0].get("summary", "")
    else:
        summaries = "\n\n".join(f"Part {i+1}: {p.get('summary','')}" for i, p in enumerate(parts))
        pending = "\n".join(f"- {a.get('task')} ({a.get('owner')}, {_status(a.get('status'))})"
                            for a in tracked.values() if _status(a.get("status")) in ACTIVE)
        red = _parse(_complete(provider, model, f"{REDUCE}\n\n{summaries}\n\nPENDING ACTIONS:\n{pending or '(none)'}"))
        summary = red.get("summary") or summaries

    items, seen = [], set()
    for a in tracked.values():
        owner = _owner(a.get("owner"), people)
        key = (re.sub(r"\W+", " ", str(a.get("task", "")).lower()).strip(), owner)
        if key in seen:
            continue
        seen.add(key)
        src = by_id.get(str(a.get("message_id", "")))
        ev = by_id.get(str(a.get("status_message_id", ""))) or src
        items.append(ActionItem(
            task=a.get("task", ""), owner=owner, due=_due(a.get("due")),
            source_message_id=src.id if src else str(a.get("message_id", "")),
            source_time=src.local().strftime("%Y-%m-%d %H:%M IST") if src else "",
            source_sender=src.sender if src else "",
            confidence=a.get("confidence", "medium"),
            topic=a.get("topic", ""),
            status=_status(a.get("status")),
            status_note=a.get("status_note", ""),
            raised_on=src.local().date().isoformat() if src else "",
            status_message_id=ev.id if ev else "",
            status_updated_on=ev.local().date().isoformat() if ev else "",
        ))
    first, last = msgs[0].local(), msgs[-1].local()
    return Digest(
        title=title,
        period=f"{first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} IST",
        message_count=len(msgs),
        participants=sorted({m.sender for m in msgs}),
        summary=summary,
        key_points=[x for p in parts for x in p.get("key_points", [])],
        decisions=[x for p in parts for x in p.get("decisions", [])],
        open_questions=[x for p in parts for x in p.get("open_questions", [])],
        action_items=items,
        method=f"llm:{provider}/{model}",
        notes=["AI-generated. Review action items, owners and dates against the source messages."],
    )

