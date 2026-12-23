"""Load Pumble data from saved Swagger JSON files and normalise it."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .models import Message, parse_ts


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _as_list(data, *keys):
    """Responses are documented as arrays, but tolerate {"messages": [...]} wrappers."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys + ("items", "data", "results"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def build_user_map(users_json) -> dict[str, str]:
    out: dict[str, str] = {}
    for u in _as_list(users_json, "users"):
        uid = u.get("id")
        name = u.get("name") or u.get("displayName") or u.get("fullName") or u.get("email")
        if uid and name:
            out[str(uid)] = str(name)
    return out


def normalise_messages(raw_messages: list[dict], users: dict[str, str]) -> list[Message]:
    seen: set[str] = set()
    out: list[Message] = []
    for m in raw_messages:
        mid = str(m.get("id", ""))
        if mid and mid in seen:  # pages / thread fetches can overlap
            continue
        seen.add(mid)
        author = str(m.get("author") or "")
        thread = m.get("threadReplyInfo") or {}
        root = ""
        if isinstance(thread, dict):
            root = str(thread.get("rootId") or thread.get("rootMessageId") or "")
        out.append(
            Message(
                id=mid,
                channel_id=str(m.get("channelId", "")),
                sender_id=author,
                sender=users.get(author, author or "unknown"),
                text=(m.get("text") or "").strip(),
                ts=parse_ts(m.get("timestamp"), m.get("timestampMilli")),
                timestamp_raw=str(m.get("timestamp", "")),
                thread_root_id=root,
                edited=bool(m.get("edited")),
                deleted=bool(m.get("deleted")),
                has_files=bool(m.get("files") or m.get("attachments")),
            )
        )
    out.sort(key=lambda x: x.ts)
    return out


def load_folder(folder: Path, users_file: Path | None = None) -> tuple[list[Message], list[str]]:
    """Read every *.json page in `folder` (except users.json) plus users.json."""
    notes: list[str] = []
    users_path = users_file or folder / "users.json"
    users = build_user_map(_read_json(users_path)) if users_path.exists() else {}
    if not users:
        notes.append("No users.json found: senders are shown as raw author IDs.")
    raw: list[dict] = []
    files = sorted(p for p in folder.glob("*.json") if p.resolve() != users_path.resolve())
    if not files:
        raise SystemExit(f"No message JSON files found in {folder}")
    for p in files:
        raw.extend(_as_list(_read_json(p), "messages"))
    notes.append(f"Loaded {len(files)} JSON file(s); completeness depends on how the pages were saved.")
    return normalise_messages(raw, users), notes


def filter_range(msgs: list[Message], start: datetime | None, end: datetime | None) -> list[Message]:
    return [m for m in msgs if (start is None or m.ts >= start) and (end is None or m.ts < end)]
