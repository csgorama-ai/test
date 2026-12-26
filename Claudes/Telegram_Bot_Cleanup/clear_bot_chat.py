#!/usr/bin/env python3
"""Delete the messages in Sandeep's chat with the status bot (both directions), as far as Telegram allows.

Telegram rule: a bot can delete a message in a private chat only while it is less than 48 hours old. Older
messages stay; clear them in the Telegram app (bot chat -> menu -> Clear history).
How: one short marker message is sent to learn the newest message id, then deleteMessages is called for the ids
below it in blocks of 100 (ids that are gone or too old are skipped by Telegram). Human pace: 6-15 s between calls.
Token and chat id are read from ~/Downloads/Claudes/telegram_token.txt / telegram_chat_id.txt (never printed).
    python3 clear_bot_chat.py            # newest id down to newest-3000
    python3 clear_bot_chat.py --span 800
"""
import argparse, json, random, re, time, urllib.parse, urllib.request
from pathlib import Path

BASE = Path.home() / "Downloads" / "Claudes"


def api(tok, method, **params):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, list) else v) for k, v in params.items()}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/{method}", data=data, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=int, default=3000, help="how many message ids below the newest to try")
    a = ap.parse_args()
    tok = re.search(r"\d{6,12}:[A-Za-z0-9_-]{30,}", (BASE / "telegram_token.txt").read_text()).group(0)
    chat = (BASE / "telegram_chat_id.txt").read_text().strip()
    r = api(tok, "sendMessage", chat_id=chat, text="(clearing this chat)")
    if not r.get("ok"):
        raise SystemExit(f"could not send the marker message: {r.get('description')}")
    top = r["result"]["message_id"]
    print(f"newest message id {top}; trying ids {top} down to {max(1, top - a.span)}")
    # A block fails as a whole when any id in it is older than 48 h, so walk down from the newest id in blocks
    # of 10; a failing block is retried id by id; stop after 10 ids in a row that cannot be deleted (all older).
    calls, deleted, too_old, hi = 0, 0, 0, top
    def call(ids):
        nonlocal calls
        if calls:
            time.sleep(random.uniform(6, 15))
        calls += 1
        r = api(tok, "deleteMessages", chat_id=chat, message_ids=ids)
        if r.get("error_code") == 429:
            raise SystemExit(f"Telegram said 'too many requests' - stopped (retry after 45 min): {r.get('description')}")
        return r.get("ok")
    while hi > max(0, top - a.span) and too_old < 10:
        ids = list(range(hi, max(0, hi - 10), -1))
        if call(ids):
            deleted += len(ids); too_old = 0
            print(f"  ids {ids[-1]}-{ids[0]}: deleted (or already gone)")
        else:
            for i in ids:
                if call([i]):
                    deleted += 1; too_old = 0
                else:
                    too_old += 1
                    if too_old >= 10:
                        break
            print(f"  ids {ids[-1]}-{ids[0]}: one by one, {too_old} too old in a row")
        hi -= 10
    print(f"stopped at id {hi}; about {deleted} id(s) cleared")
    print(f"done: {calls} call(s). Messages older than 48 h cannot be deleted by a bot - use Clear history in the app.")


if __name__ == "__main__":
    main()
