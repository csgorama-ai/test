"""Progress notifications for long-running scrapers — ntfy only (no email).

Previously emailed via Gmail SMTP. All callers of send_notification / Milestones
now get phone pushes via Claudes/ntfy instead.

    from email_notify import send_notification, Milestones
    send_notification("Instagram search finished", "body text")

    milestones = Milestones("Instagram search", [50, 75])
    milestones.update(done, total, extra="found 120")

CLI test:  python3 email_notify.py --test
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Optional

CONFIG_PATH = Path(__file__).resolve().parent / "email_notify_config.json"

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as _ntfy
except Exception:  # noqa: BLE001
    def _ntfy(*_a, **_k):
        return False


def load_notify_config(path: Path = CONFIG_PATH) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def notify_ready(cfg: Optional[dict] = None) -> bool:
    """True when ntfy is usable (email path retired)."""
    cfg = cfg if cfg is not None else load_notify_config()
    # Prefer Claudes/ntfy/ntfy_config.json; allow explicit disable in email_notify_config
    if cfg.get("enabled") is False:
        return False
    return True


def send_notification(subject: str, body: str, log: Optional[Callable[[str], None]] = None) -> bool:
    """Push one ntfy message. Never raises; returns True when accepted.

    Email SMTP delivery is disabled — scrapers and campaigns use phone alerts only.
    """
    _log = log or print
    cfg = load_notify_config()
    if not notify_ready(cfg):
        _log(f"[Notify] ntfy disabled ({CONFIG_PATH.name}) — skipped: {subject}")
        return False
    tags = "bell"
    lower = (subject or "").lower()
    if "fail" in lower or "error" in lower or "stopped" in lower:
        tags = "x"
        priority = "high"
    elif "finish" in lower or "done" in lower or "%" in (subject or ""):
        tags = "white_check_mark" if "finish" in lower or "done" in lower else "chart_with_upwards_trend"
        priority = "default"
    else:
        priority = "default"
    try:
        ok = _ntfy(subject, body or "", tags=tags, priority=priority, log=_log)
        if ok:
            _log(f"[Notify] ntfy: {subject}")
        return bool(ok)
    except Exception as exc:  # noqa: BLE001
        _log(f"[Notify] ntfy failed ({type(exc).__name__}): {subject}")
        return False


class Milestones:
    """Notify once when progress first reaches each percentage (e.g. 50, 75)."""

    def __init__(self, job: str, percents=(50, 75), log: Optional[Callable[[str], None]] = None,
                 min_total: int = 20):
        self.job = job
        self.pending = sorted(int(p) for p in percents)
        self.log = log
        self.min_total = min_total

    def update(self, done: int, total: int, extra: str = "") -> None:
        if not total or total < self.min_total:
            return
        pct = 100 * done / total
        reached = [p for p in self.pending if pct >= p]
        if not reached:
            return
        self.pending = [p for p in self.pending if p not in reached]
        top = reached[-1]
        send_notification(
            f"{self.job}: {top}% done",
            f"{self.job} reached {top}% ({done}/{total}).\n{extra}".strip(),
            log=self.log,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="ntfy notifications for scripts (email retired)")
    parser.add_argument("--test", action="store_true", help="Send a test ntfy notification")
    args = parser.parse_args()
    if args.test:
        return 0 if send_notification("Test notification", "Script ntfy notifications are working.") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
