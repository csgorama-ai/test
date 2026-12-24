"""Per-developer reports.

Every channel with at least one developer as a member (minus exclude_channels in team.json) is fetched and
analysed once. Every action owned by a developer (in any channel) goes into that developer's report, plus
unassigned actions from their own DM and "all team" actions from channels they are a member of.
Summary, key points and decisions in a developer report come from their DM only.
"""
from __future__ import annotations

import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from . import llm
from .cli import _client, _day, _fetch
from .loader import build_user_map, filter_range, normalise_messages
from .models import ACTIVE, IST, Digest, Message
from .pumble_client import PumbleError
from .report import write_all


EVERYONE = re.compile(r"\b(all|everyone|everybody|team)\b", re.I)


FAILED_CHATS: list[str] = []   # chats whose analysis failed in this run (shown in the Telegram caption)


def _owns(owner: str, aliases: list[str]) -> bool:
    low = owner.lower()
    return any(re.search(rf"\b{re.escape(a.lower())}", low) for a in aliases)


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


def _discover(client, devs: dict[str, dict], own_dms: dict[str, str], exclude: set[str], since_milli: int):
    """Every channel with at least one developer as a member and activity since the start date.

    Returns ({label: channel_id}, {label: member names}, skipped notes).
    """
    users = build_user_map(client.list_users())
    data = client.list_channels()
    chats, members, skipped = {}, {}, []
    for it in data if isinstance(data, list) else (data or {}).get("channels", []):
        ch = it.get("channel", it)
        cid, typ, name = ch.get("id"), str(ch.get("channelType", "")).upper(), ch.get("name") or ""
        names = [users.get(u.get("id") if isinstance(u, dict) else u, "") for u in it.get("users") or ch.get("users") or []]
        devs_in = [n for n, cfg in devs.items() if any(_owns(m, cfg.get("aliases") or [n]) for m in names)]
        if typ == "SELF" or not devs_in:
            continue
        if name.lower() in exclude or cid in exclude:
            skipped.append(f"#{name} (excluded in team.json)")
            continue
        if (ch.get("lastMessageTimestampMilli") or since_milli) < since_milli:
            skipped.append(f"{'#' + name if name else 'DM ' + ', '.join(devs_in)} (no messages since the start date)")
            continue
        if cid in own_dms:
            label = f"{own_dms[cid]} DM"
        elif typ == "DIRECT":
            label = "Group chat " + ", ".join(devs_in)
        else:
            label = f"#{name}"
        chats[label], members[label] = cid, names
    return chats, members, skipped


def run_team(team_file: Path, channels_file: Path, date_from: str, date_to: str, model: str, out_root: Path,
             with_threads: bool = True, provider: str = "deepseek") -> list[Path]:
    team = json.loads(team_file.read_text(encoding="utf-8"))
    channels = json.loads(channels_file.read_text(encoding="utf-8"))
    devs: dict[str, dict] = team["developers"]
    own_dms = {channels.get(cfg["chat"], cfg["chat"]): name for name, cfg in devs.items()}

    start, end = _day(date_from, IST), _day(date_to, IST, end=True)
    now = datetime.now(IST)
    meta = dict(requested_range=f"{date_from} to {date_to} (IST)", generated_at=f"{now:%Y-%m-%d %H:%M} IST",
                as_of=min(date_to, now.date().isoformat()))

    client = _client()
    chats, members, skipped = _discover(client, devs, own_dms, {x.lower() for x in team.get("exclude_channels", [])},
                                        int(start.timestamp() * 1000))
    for s in skipped:
        print("  skipped", s)
    loaded: dict[str, tuple[list[Message], list[str]]] = {}
    fetch_errors = []
    for label, cid in chats.items():
        try:
            users_json, raw, notes = _fetch(client, cid, with_threads, since=start)
        except PumbleError as e:  # e.g. a public channel the key's user has not joined
            fetch_errors.append(f"{label}: fetch failed ({str(e)[:120]})")
            continue
        msgs = filter_range(normalise_messages(raw, build_user_map(users_json)), start, end)
        print(f"  {label}: {len(msgs)} message(s) in range")
        loaded[label] = (msgs, notes)

    def analyse(label: str) -> tuple[str, Digest | None, str]:
        msgs, notes = loaded[label]
        if not msgs:
            return label, None, ""
        for attempt in (1, 2):   # Mac 2026-12-22: DeepSeek sometimes returns broken JSON - one more try
            try:
                d = llm.analyse(msgs, f"Chat digest: {label} ({date_from} to {date_to})", provider, model)
                break
            except (RuntimeError, ValueError) as e:  # one bad chat should not sink the whole run
                if attempt == 2:
                    FAILED_CHATS.append(label)
                    return label, None, f"{label}: analysis failed ({str(e)[:120]})"
                print(f"  {label}: analysis failed ({str(e)[:80]}) - trying once more in 15 s")
                __import__("time").sleep(15)
        d.notes = notes + d.notes
        for k, v in meta.items():
            setattr(d, k, v)
        return label, d, ""

    print(f"Analysing {sum(1 for m, _ in loaded.values() if m)} chat(s) with {provider}/{model}...")
    # Mac: one DeepSeek request at a time, 6-15 s apart (human-speed rule); was 4 in parallel
    import random, time
    results = []
    for i, label in enumerate(loaded):
        if i and loaded[label][0]:
            time.sleep(random.uniform(6, 15))
        results.append(analyse(label))
    digests = {label: d for label, d, _ in results}
    failures = fetch_errors + [err for _, _, err in results if err]
    for f in failures:
        print("WARNING:", f)

    paths: list[Path] = []
    stem_tail = f"{date_from}_to_{date_to}"
    all_aliases = [cfg.get("aliases") or [name] for name, cfg in devs.items()]
    for label, d in digests.items():
        if d:
            paths += write_all(d, loaded[label][0], out_root / "chats" / _slug(label), f"{_slug(label)}_{stem_tail}")

    for name, cfg in devs.items():
        aliases = cfg.get("aliases") or [name]
        own = f"{name} DM"
        items, sources = [], []
        for label, d in digests.items():
            if not d:
                continue
            in_chat = any(_owns(p, aliases) for p in members.get(label) or d.participants)
            mine = [replace(a, channel=label) for a in d.action_items
                    if _owns(a.owner, aliases) or (label == own and a.owner == "Unassigned")
                    or (in_chat and EVERYONE.search(a.owner) and not any(_owns(a.owner, al) for al in all_aliases))]
            for a in mine:  # 'Aniket' / 'Aniket Kulkarni' -> one owner group; shared owners stay as written
                if _owns(a.owner, aliases) and sum(_owns(a.owner, al) for al in all_aliases) == 1 \
                        and not re.search(r"[,&/]|\band\b", a.owner):
                    a.owner = name
            if mine:
                sources.append(f"{label} ({len(mine)})")
                items += mine
        # user 2026-12-22: developer sheets list ONLY incomplete actions (open, in progress, blocked, unclear);
        # anything confirmed done (or cancelled) is left out
        done_items = [a for a in items if a.status not in ACTIVE]
        closed = len(done_items)
        items = [a for a in items if a.status in ACTIVE]
        dm, dm_msgs = digests.get(own), loaded.get(own, ([], []))[0]
        rep = Digest(
            title=f"Developer report: {name} ({date_from} to {date_to})",
            period=dm.period if dm else "n/a",
            message_count=len(dm_msgs),
            participants=dm.participants if dm else [],
            summary=dm.summary if dm else f"No direct messages with {name} in this range.",
            key_points=dm.key_points if dm else [],
            decisions=dm.decisions if dm else [],
            open_questions=dm.open_questions if dm else [],
            action_items=items,
            method=f"llm:{provider}/{model}",
            notes=[f"Actions owned by {name} from: {', '.join(sources) or 'no chat'}. "
                   f"Message counts, summary, key points and decisions are from the {own} only.",
                   *(f"Not included: {f}" for f in failures),
                   "AI-generated. Review action items, owners and dates against the source messages."],
            **meta,
        )
        dev_paths = write_all(rep, dm_msgs, out_root / name, f"{name}_{stem_tail}")
        csv_copy = out_root / f"{name}_actions_{stem_tail}.csv"  # all developer CSVs side by side at the top level
        shutil.copyfile(next(p for p in dev_paths if p.name.startswith("action_items")), csv_copy)
        paths += dev_paths + [csv_copy]
        # user 2026-12-22: the done / cancelled actions as a separate set in done/ (kept locally, not sent on Telegram)
        done_rep = replace(rep, title=f"Done actions: {name} ({date_from} to {date_to})", action_items=done_items)
        done_dir = out_root / "done"
        done_paths = write_all(done_rep, dm_msgs, done_dir / name, f"{name}_done_{stem_tail}")
        shutil.copyfile(next(p for p in done_paths if p.name.startswith("action_items")),
                        done_dir / f"{name}_done_{stem_tail}.csv")
        print(f"  {name}: {len(items)} open action(s) ({closed} done/cancelled left out) -> {csv_copy.name}")
    return paths
