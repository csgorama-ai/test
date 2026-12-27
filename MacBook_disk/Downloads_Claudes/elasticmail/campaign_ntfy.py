"""Shared ntfy helpers for Elastic Email campaign senders.

Phone alerts only — no progress emails. Import from any send_emails.py:

    from campaign_ntfy import (
        ntfy_notify, progress_every_from_cfg, ntfy_campaign_started,
        ntfy_campaign_progress, ntfy_campaign_finished, ntfy_campaign_failed,
    )
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any, Optional

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001 — optional phone pings
    def ntfy_notify(*_a, **_k):
        return False

DEFAULT_PROGRESS_EVERY = 1000


def ntfy_enabled() -> bool:
    return not bool(os.environ.get("NTFY_OUTER_WRAP"))


def progress_every_from_cfg(campaign: Optional[dict] = None) -> int:
    campaign = campaign or {}
    try:
        every = int(campaign.get("progress_every") or DEFAULT_PROGRESS_EVERY)
    except (TypeError, ValueError):
        every = DEFAULT_PROGRESS_EVERY
    return max(0, every)


def ntfy_campaign_started(label: str, message: str) -> None:
    if not ntfy_enabled():
        return
    ntfy_notify(f"Started: {label}", message, tags="hourglass_flowing_sand")


def ntfy_campaign_progress(
    label: str,
    sent: int,
    *,
    failed: int = 0,
    invalid: int = 0,
    limit: Optional[int] = None,
    started_at: Optional[float] = None,
    log=None,
) -> None:
    if not ntfy_enabled():
        return
    hours = max(((time.time() - started_at) / 3600) if started_at else 0, 1e-6)
    rate = sent / hours if started_at else 0
    scope = f"{sent}/{limit}" if limit else str(sent)
    msg = (
        f"Progress: sent {scope} | failed {failed} | invalid {invalid}"
        + (f" | {rate:.0f}/h" if started_at else "")
    )
    if log:
        try:
            log(msg)
        except Exception:
            pass
    ntfy_notify(f"{label}: {sent} sent", msg, tags="chart_with_upwards_trend")


def ntfy_campaign_finished(label: str, sent: int, failed: int = 0, invalid: int = 0,
                           extra: str = "") -> None:
    if not ntfy_enabled():
        return
    body = f"sent {sent}, failed {failed}, invalid {invalid}"
    if extra:
        body = f"{body}\n{extra}"
    ntfy_notify(f"Finished: {label}", body, tags="white_check_mark")


def ntfy_campaign_failed(label: str, error: Any) -> None:
    if not ntfy_enabled():
        return
    ntfy_notify(
        f"Failed: {label}",
        f"{type(error).__name__}: {error}" if not isinstance(error, str) else error,
        tags="x",
        priority="high",
    )


def maybe_ntfy_progress(
    label: str,
    sent: int,
    progress_every: int,
    *,
    failed: int = 0,
    invalid: int = 0,
    limit: Optional[int] = None,
    started_at: Optional[float] = None,
    log=None,
) -> None:
    if not progress_every or sent <= 0 or sent % progress_every != 0:
        return
    ntfy_campaign_progress(
        label, sent, failed=failed, invalid=invalid, limit=limit,
        started_at=started_at, log=log,
    )
