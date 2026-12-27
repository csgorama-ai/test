#!/usr/bin/env python3
"""Daily: delete the messages in the status-bot chat that are OLDER THAN 24 HOURS (user 2026-12-26), both sides.

How it knows the age: shared/ntfy_gate.py notes message_id + time of every message the scripts send
(~/Downloads/Claudes/telegram_sent_ids.jsonl). Message ids in one chat only go up, so every id up to the newest
logged message that is more than 24 h old is older than 24 h - Sandeep's own messages and the Windows PC's messages
included. Telegram lets a bot delete a message only while it is less than 48 h old, so a daily run catches each
message once (between 24 and 48 h). Blocks of 10 ids per call, 6-15 s between calls; stops after 10 ids in a row
that cannot be deleted. Remembers the highest id already cleaned (data/clear_state.json). Sends no Telegram (a
message about deleting messages would itself be a message); FAILED only on an error.
    python3 clear_old_messages.py [--dry-run]
"""
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path.home() / "Downloads" / "Claudes"
SENT = BASE / "telegram_sent_ids.jsonl"
STATE = HERE / "data" / "clear_state.json"
LOG = HERE / "logs" / "clear_old_messages.log"
DRY = "--dry-run" in sys.argv
AGE = 24 * 3600


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def api(tok, method, **params):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, list) else v) for k, v in params.items()}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/{method}", data=data, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")


def main() -> int:
    tok = re.search(r"\d{6,12}:[A-Za-z0-9_-]{30,}", (BASE / "telegram_token.txt").read_text()).group(0)
    chat = (BASE / "telegram_chat_id.txt").read_text().strip()
    now = time.time()
    rows = []
    if SENT.exists():
        for line in SENT.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    old = [r["id"] for r in rows if r.get("at", now) <= now - AGE]
    if not old:
        log("no logged message is older than 24 h yet - nothing to do"); return 0
    top = max(old)
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    floor = int(st.get("cleaned_up_to", 0))
    log(f"deleting ids {top} down to {floor + 1} (older than 24 h){' - DRY RUN' if DRY else ''}")
    calls = deleted = too_old = 0
    hi = top
    while hi > floor and too_old < 10:
        ids = list(range(hi, max(floor, hi - 10), -1))
        if calls:
            time.sleep(random.uniform(6, 15))
        calls += 1
        if DRY:
            deleted += len(ids); hi -= 10; continue
        r = api(tok, "deleteMessages", chat_id=chat, message_ids=ids)
        if r.get("error_code") == 429:
            log("Telegram: too many requests - stopped (next run tomorrow)"); break
        if r.get("ok"):
            deleted += len(ids); too_old = 0
        else:
            for i in ids:                                  # a block fails as a whole if one id is too old
                time.sleep(random.uniform(1, 2))
                if api(tok, "deleteMessages", chat_id=chat, message_ids=[i]).get("ok"):
                    deleted += 1; too_old = 0
                else:
                    too_old += 1
        hi -= 10
    if not DRY:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps({"cleaned_up_to": top, "at": time.strftime("%Y-%m-%d %H:%M")}))
        keep = [r for r in rows if r.get("at", now) > now - 3 * 86400]      # the log keeps 3 days
        SENT.write_text("".join(json.dumps(r) + "\n" for r in keep), encoding="utf-8")
    log(f"done: {calls} call(s), about {deleted} id(s) cleared")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        log(f"[ERROR] {type(e).__name__}: {str(e)[:150]}")
        try:
            sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
            from ntfy_gate import _telegram
            _telegram("Telegram bot cleanup: FAILED", f"{type(e).__name__}: {str(e)[:150]}\nACTION - see Telegram_Bot_Cleanup/logs")
        except Exception:
            pass
        sys.exit(1)
