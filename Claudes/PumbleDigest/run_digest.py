#!/usr/bin/env python
"""One-command Pumble DM digest (fetch -> DeepSeek summary + action items).

Examples
  python run_digest.py shreekar                      # last 14 days
  python run_digest.py shreekar --days 30
  python run_digest.py saad --from 2026-12-01 --to 2026-12-09
  python run_digest.py 6a6071d346f029e38dc503c7      # raw channel ID also works
  python run_digest.py --list                        # show mnemonics
  python run_digest.py --team --days 14              # one report per developer in team.json

Needs in .env: PUMBLE_API_KEY, DEEPSEEK_API_KEY (optional DEEPSEEK_API_KEY_2 fallback).
Mnemonics live in channels.json ({"name": "channelId"}).
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from pumble_digest.cli import main as digest_main
from pumble_digest.models import IST

HERE = Path(__file__).resolve().parent


def open_path(path) -> None:
    """Open a file or folder with the OS default app (Windows, macOS, Linux)."""
    import os
    import subprocess
    if sys.platform.startswith("win"):
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)


RUN_STARTED = __import__("time").time()


def zip_and_send(folder: Path, title: str, since: float | None = None) -> bool:
    """Zip the report folder (next to it, <folder>.zip) and send it on Telegram (shared ntfy_gate helper; no token
    in this project). Telegram bots accept files up to 50 MB."""
    import zipfile
    folder = Path(folder)
    since = RUN_STARTED if since is None else since          # user 2026-12-22: ONLY files written by this run
    # user 2026-12-22: the zip holds ONLY the result of this run = one actions CSV per developer
    # (<Name>_actions_<from>_to_<to>.csv in the top of the folder) - no digests, transcripts or older files.
    pattern = "*_actions_*.csv" if (folder / "chats").exists() or folder.name.startswith("team_") else "action_items_*.csv"
    files = sorted(p for p in folder.glob(pattern)            # '._*' = macOS side files on the exFAT disk
                   if p.is_file() and not p.name.startswith("._") and p.stat().st_mtime >= since - 1)
    print(f"Telegram zip: {len(files)} file(s): {', '.join(p.name for p in files)}")
    if not files:
        print("Telegram: no report files to send")
        return False
    z = folder.with_suffix(".zip")
    z.unlink(missing_ok=True)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.name)
    mb = z.stat().st_size / 1e6
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_document
    except Exception as e:  # noqa: BLE001
        print(f"Telegram not available: {e}")
        return False
    if mb > 49:
        _telegram("❗ IMPORTANT\n" + title + ": FAILED", f"The zip is {mb:.0f} MB (Telegram limit 50 MB). ACTION - see {z}")
        return False
    ok = telegram_document(str(z), f"❗ IMPORTANT\n{title}: {len(files)} files ({mb:.1f} MB)", "application/zip")   # user 2026-12-24
    print(f"Telegram: {'sent' if ok else 'FAILED to send'} {z.name} ({len(files)} files, {mb:.1f} MB)")
    return ok


def resolve_channel(arg: str, channels_file: Path) -> tuple[str, str]:
    """Return (label, channel_id) from a mnemonic or a raw 24-char hex ID."""
    channels = json.loads(channels_file.read_text(encoding="utf-8")) if channels_file.exists() else {}
    key = arg.strip().lower()
    if key in channels:
        return key, channels[key]
    if re.fullmatch(r"[0-9a-f]{24}", key):
        return key[:8], key
    sys.exit(f"Unknown channel '{arg}'. Known: {', '.join(channels) or '(none)'}. "
             f"Add it to {channels_file.name} or pass a 24-character channel ID.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("channel", nargs="?", help="mnemonic from channels.json, or a raw channel ID")
    ap.add_argument("--channels-file", default=str(HERE / "channels.json"))
    ap.add_argument("--list", action="store_true", help="list known mnemonics and exit")
    ap.add_argument("--team", action="store_true",
                    help="one report per developer in team.json, with their actions from all listed chats")
    ap.add_argument("--team-file", default=str(HERE / "team.json"))
    ap.add_argument("--days", type=int, default=14, help="look back N days (default 14); ignored if --from is given")
    ap.add_argument("--from", dest="date_from", help="start date YYYY-MM-DD (IST, inclusive)")
    ap.add_argument("--to", dest="date_to", help="end date YYYY-MM-DD (IST, inclusive; default today)")
    ap.add_argument("--model", default="deepseek-chat")
    ap.add_argument("--out", help="output folder (default output/<name>_<from>_<to>)")
    ap.add_argument("--no-threads", action="store_true", help="skip thread replies")
    ap.add_argument("--open", action="store_true", help="open the HTML report when finished (Windows)")
    ap.add_argument("--telegram", action="store_true",
                    help="zip the report folder and send it on Telegram when finished (Mac, 2026-12-22)")
    a = ap.parse_args()

    cf = Path(a.channels_file)
    if a.list:
        for k, v in json.loads(cf.read_text(encoding="utf-8")).items():
            print(f"{k:35s} {v}")
        return
    if not a.channel and not a.team:
        ap.error("channel is required (or use --list / --team)")

    today = datetime.now(IST).date()
    date_to = a.date_to or today.isoformat()
    date_from = a.date_from or (today - timedelta(days=a.days)).isoformat()

    if a.team:
        from pumble_digest.cli import _load_dotenv
        from pumble_digest.team import run_team
        _load_dotenv()
        out = Path(a.out or HERE / "output" / f"team_{date_from}_to_{date_to}")
        print(f"Developer reports | {date_from} to {date_to} (IST) | model {a.model}")
        try:
            run_team(Path(a.team_file), cf, date_from, date_to, a.model, out, with_threads=not a.no_threads)
        except RuntimeError as e:  # PumbleError and LLM HTTP errors
            sys.exit(str(e))
        print(f"\nReports: {out}  (one folder per developer; per-chat digests in 'chats')")
        if a.telegram:
            from pumble_digest.team import FAILED_CHATS
            warn = f" | NOT analysed: {', '.join(FAILED_CHATS)}" if FAILED_CHATS else ""
            if not zip_and_send(out, f"Pumble team reports {date_from} to {date_to}{warn}"):
                sys.exit("Reports written, but the zip was NOT sent on Telegram (see above).")
        if a.open:
            open_path(out)
        return

    label, channel_id = resolve_channel(a.channel, cf)
    stem = f"{label}_{date_from}_to_{date_to}"
    out = a.out or str(HERE / "output" / stem)

    argv = ["digest", "--channel-id", channel_id, "--from", date_from, "--to", date_to,
            "--llm", "deepseek", "--model", a.model, "--out", out, "--stem", stem,
            "--title", f"DM digest: {label} ({date_from} to {date_to})"]
    if a.no_threads:
        argv.append("--no-threads")
    print(f"Channel '{label}' | {date_from} to {date_to} (IST) | model {a.model}")
    print("Fetching from Pumble and summarising with DeepSeek (this can take a few minutes)...")
    digest_main(argv)
    report = Path(out) / f"digest_{stem}.html"
    if a.telegram:
        if not zip_and_send(Path(out), f"Pumble digest {label} {date_from} to {date_to}"):
            sys.exit("Reports written, but the zip was NOT sent on Telegram (see above).")
    print(f"\nReport: {report}\n        {report.with_suffix('.md')}")
    if a.open and report.exists():
        open_path(report)


if __name__ == "__main__":
    main()

