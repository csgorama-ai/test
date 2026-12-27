#!/usr/bin/env python3
"""Push phone notifications via ntfy (Mac Claudes scripts).

Config: Claudes/ntfy/ntfy_config.json
  {"enabled": true, "server": "https://ntfy.sh",
   "topic": "sandeep-macbook-claudes", "token": "", "device_label": "MacBook"}

  from ntfy_notify import notify
  notify("Campaign finished", "sent 2000", priority="default", tags="white_check_mark")

CLI:
  python3 ntfy_notify.py --test
  python3 ntfy_notify.py --title "Done" --message "ok" --tags white_check_mark
"""

from __future__ import annotations

import argparse
import json
import socket
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Optional

CONFIG_PATH = Path(__file__).resolve().parent / "ntfy_config.json"


def load_config(path: Path = CONFIG_PATH) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def notify_ready(cfg: Optional[dict] = None) -> bool:
    cfg = cfg if cfg is not None else load_config()
    return bool(cfg.get("enabled", True) and (cfg.get("topic") or "").strip())


def notify(
    title: str,
    message: str = "",
    *,
    priority: str = "default",
    tags: str = "",
    log=print,
) -> bool:
    """POST one ntfy message. Never raises; returns True when accepted."""
    cfg = load_config()
    if not notify_ready(cfg):
        if log:
            log(f"[ntfy] not configured ({CONFIG_PATH.name}) — skipped: {title}")
        return False

    server = (cfg.get("server") or "https://ntfy.sh").rstrip("/")
    topic = (cfg.get("topic") or "").strip()
    token = (cfg.get("token") or "").strip()
    device = (cfg.get("device_label") or socket.gethostname().split(".")[0]).strip()
    body = (message or "").strip()
    if body:
        body = f"{body}\n\n{device} · {datetime.now():%Y-%m-%d %H:%M}"
    else:
        body = f"{device} · {datetime.now():%Y-%m-%d %H:%M}"

    url = f"{server}/{topic}"
    headers = {
        "Title": title[:250],
        "Priority": priority or "default",
        "Content-Type": "text/plain; charset=utf-8",
    }
    if tags:
        headers["Tags"] = tags
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        url, data=body.encode("utf-8"), headers=headers, method="POST",
    )

    def _post(t=None, b=None):
        r2 = req
        if t or b:
            h = dict(headers)
            if t:
                h["Title"] = t
            r2 = urllib.request.Request(url, data=(b or body).encode("utf-8"), headers=h, method="POST")
        with urllib.request.urlopen(r2, timeout=20) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    try:   # shared gate (user 2026-12-11): conclusions only, one ntfy per 30 min across all scripts, rest -> email
        import sys as _s
        if "/Volumes/Seagate/Claudes/shared" not in _s.path:
            _s.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import gate_send
        ok = gate_send(title, body, _post)
        if log:
            log(f"[ntfy] {'sent' if ok else 'held (gate)'}: {title}")
        return ok
    except ImportError:
        pass
    try:
        ok = _post()
        if log:
            log(f"[ntfy] {'ok' if ok else 'failed'}: {title}")
        return ok
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if log:
            log(f"[ntfy] failed ({type(exc).__name__}): {title}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Send an ntfy notification")
    parser.add_argument("--test", action="store_true", help="Send a test ping")
    parser.add_argument("--title", default="")
    parser.add_argument("--message", default="")
    parser.add_argument("--priority", default="default")
    parser.add_argument("--tags", default="")
    args = parser.parse_args()
    if args.test:
        ok = notify(
            "MacBook ntfy test",
            "If you see this on your phone, the Mac topic is working.",
            priority="high",
            tags="iphone,white_check_mark",
        )
        return 0 if ok else 1
    if not args.title:
        parser.error("pass --title or --test")
    ok = notify(args.title, args.message, priority=args.priority, tags=args.tags)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
