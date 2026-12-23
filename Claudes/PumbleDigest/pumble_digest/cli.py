"""Command line interface.

  python -m pumble_digest channels
  python -m pumble_digest fetch  --channel-id ID --out raw/
  python -m pumble_digest digest --input raw/ [--from 2026-12-01 --to 2026-12-08] [--llm anthropic --model M]
  python -m pumble_digest digest --channel-id ID            (fetch + digest in one step)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import heuristic, llm
from .loader import build_user_map, filter_range, load_folder, normalise_messages
from .models import IST
from .pumble_client import DEFAULT_BASE_URL, PumbleClient, PumbleError
from .report import write_all


def _load_dotenv() -> None:
    """Load .env from the current folder and from the project folder."""
    for path in (Path(".env"), Path(__file__).resolve().parent.parent / ".env"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def _client() -> PumbleClient:
    return PumbleClient(os.environ.get("PUMBLE_API_KEY", ""), os.environ.get("PUMBLE_BASE_URL", DEFAULT_BASE_URL))


def _day(s: str, tz, end: bool = False) -> datetime:
    d = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=tz)
    return (d + timedelta(days=1) if end else d).astimezone(timezone.utc)  # --to is inclusive of that day


def cmd_channels(_a) -> None:
    c = _client()
    users = build_user_map(c.list_users())
    for d in c.list_dms():
        names = ", ".join(users.get(u, str(u)) for u in d["users"])
        print(f"{d['id']}\t{d['type']}\t{names}")


def _fetch(c: PumbleClient, channel_id: str, with_threads: bool, since: datetime | None = None):
    users_json = c.list_users()
    raw, notes = c.list_messages(channel_id, since_milli=int(since.timestamp() * 1000) if since else None)
    if with_threads:
        have = {m.get("id") for m in raw}
        for m in list(raw):
            if m.get("threadRootInfo"):
                for r in c.fetch_thread_replies(channel_id, m["id"]):
                    if r.get("id") not in have:
                        have.add(r.get("id"))
                        raw.append(r)
    return users_json, raw, notes


def cmd_fetch(a) -> None:
    users_json, raw, notes = _fetch(_client(), a.channel_id, not a.no_threads)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "users.json").write_text(json.dumps(users_json, indent=2), encoding="utf-8")
    (out / "messages_001.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
    print(f"Saved {len(raw)} messages to {out}")
    for n in notes:
        print("NOTE:", n)


def cmd_digest(a) -> None:
    notes: list[str] = []
    if a.input:
        msgs, notes = load_folder(Path(a.input), Path(a.users) if a.users else None)
    elif a.channel_id:
        users_json, raw, notes = _fetch(_client(), a.channel_id, not a.no_threads)
        msgs = normalise_messages(raw, build_user_map(users_json))
    else:
        sys.exit("Provide --input FOLDER (saved Swagger JSON) or --channel-id ID (live API).")

    tz = timezone.utc if a.utc else IST
    msgs = filter_range(
        msgs,
        _day(a.date_from, tz) if a.date_from else None,
        _day(a.date_to, tz, end=True) if a.date_to else None,
    )
    if not msgs:
        sys.exit("No messages in the selected range.")

    title = a.title or "Pumble conversation digest"
    if a.llm:
        if not a.model:
            sys.exit("--model is required with --llm (e.g. --llm anthropic --model <model-name>).")
        digest = llm.analyse(msgs, title, a.llm, a.model)
    else:
        digest = heuristic.analyse(msgs, title)
    digest.notes = notes + digest.notes
    if a.date_from or a.date_to:
        digest.requested_range = f"{a.date_from or 'start'} to {a.date_to or 'latest'} ({'UTC' if a.utc else 'IST'})"
    now = datetime.now(IST)
    digest.generated_at = f"{now:%Y-%m-%d %H:%M} IST"
    # Overdue / age are measured to the end of the requested range (never past today).
    digest.as_of = min(a.date_to, now.date().isoformat()) if a.date_to else msgs[-1].local().date().isoformat()

    paths = write_all(digest, msgs, Path(a.out), a.stem or "")
    print(f"{digest.message_count} messages, {len(digest.action_items)} action item(s) [{digest.method}]")
    for p in paths:
        print("  wrote", p)
    for n in digest.notes:
        print("NOTE:", n)


def main(argv=None) -> None:
    _load_dotenv()
    ap = argparse.ArgumentParser(prog="pumble_digest", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("channels", help="list your DMs (id, type, participants)").set_defaults(fn=cmd_channels)

    f = sub.add_parser("fetch", help="download raw messages + users to a folder")
    f.add_argument("--channel-id", required=True)
    f.add_argument("--out", default="raw")
    f.add_argument("--no-threads", action="store_true", help="skip thread replies")
    f.set_defaults(fn=cmd_fetch)

    d = sub.add_parser("digest", help="summarise and extract action items")
    d.add_argument("--input", help="folder of saved Swagger JSON pages (+ users.json)")
    d.add_argument("--users", help="path to users.json if not inside --input")
    d.add_argument("--channel-id", help="fetch live from Pumble instead of --input")
    d.add_argument("--no-threads", action="store_true")
    d.add_argument("--from", dest="date_from", help="start date YYYY-MM-DD (inclusive)")
    d.add_argument("--to", dest="date_to", help="end date YYYY-MM-DD (inclusive)")
    d.add_argument("--utc", action="store_true", help="interpret --from/--to as UTC (default IST)")
    d.add_argument("--llm", choices=["anthropic", "openai", "deepseek"], help="use an LLM for the summary")
    d.add_argument("--model", help="model name for --llm")
    d.add_argument("--title")
    d.add_argument("--stem", help="suffix added to output file names, e.g. shreekar_2026-12-01_to_2026-12-09")
    d.add_argument("--out", default="output")
    d.set_defaults(fn=cmd_digest)

    args = ap.parse_args(argv)
    try:
        args.fn(args)
    except PumbleError as e:
        sys.exit(f"Pumble error: {e}")
    except RuntimeError as e:
        sys.exit(str(e))
