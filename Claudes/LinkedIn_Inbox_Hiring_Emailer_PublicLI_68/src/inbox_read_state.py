#!/usr/bin/env python3
"""Persistent watermark: through which calendar date inbox mail was successfully read.

Stored in this project's data/inbox_mail_read.db (not the hiring applications DB).
Sending mail is irrelevant — a successful IMAP read/save cycle advances the watermark.
"""
from __future__ import annotations

import logging
import os
import sqlite3
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)

_PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(_PROJECT_ROOT, "data", "inbox_mail_read.db")


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS inbox_read_watermark (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            read_through_date TEXT NOT NULL,
            last_success_at TEXT NOT NULL,
            last_success_day TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def get_watermark() -> dict | None:
    """Return {read_through_date, last_success_at, last_success_day} or None."""
    try:
        with _connect() as conn:
            row = conn.execute(
                "SELECT read_through_date, last_success_at, last_success_day "
                "FROM inbox_read_watermark WHERE id = 1"
            ).fetchone()
        if not row:
            return None
        return {
            "read_through_date": row[0],
            "last_success_at": row[1],
            "last_success_day": row[2],
        }
    except Exception as e:
        logger.warning(f"  Could not read inbox mail watermark: {e}")
        return None


def mark_inbox_mail_read_success(read_through: date | None = None) -> None:
    """Record that inbox mail has been successfully read through read_through (default: today)."""
    through = read_through or date.today()
    now = datetime.now()
    try:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO inbox_read_watermark (id, read_through_date, last_success_at, last_success_day)
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    read_through_date = excluded.read_through_date,
                    last_success_at = excluded.last_success_at,
                    last_success_day = excluded.last_success_day
                """,
                (through.isoformat(), now.strftime("%Y-%m-%d %H:%M:%S"), now.date().isoformat()),
            )
            conn.commit()
        logger.info(
            f"  Inbox read watermark saved: read through {through.isoformat()} "
            f"(successful run day {now.date().isoformat()})"
        )
    except Exception as e:
        logger.warning(f"  Could not save inbox mail watermark: {e}")


def compute_imap_since_date(lookback_days: int = 14) -> tuple[date, str]:
    """Calendar date for IMAP SINCE, plus a short reason for logs.

    Rules:
    - No watermark → classic lookback window (today - lookback_days + 1).
    - Successful run already today → only from today (do not re-read prior days).
    - Otherwise → day after read_through_date (never re-read days already marked read).
    """
    today = date.today()
    floor = today - timedelta(days=max(1, int(lookback_days)) - 1)
    state = get_watermark()
    if not state or not state.get("read_through_date"):
        return floor, f"no watermark — full lookback of {lookback_days} day(s)"

    try:
        through = date.fromisoformat(state["read_through_date"])
    except ValueError:
        return floor, f"bad watermark — full lookback of {lookback_days} day(s)"

    last_ok_day = (state.get("last_success_day") or "").strip()
    if last_ok_day == today.isoformat():
        return today, (
            f"already succeeded today (read through {through.isoformat()}) — "
            f"scan from today only"
        )

    since = through + timedelta(days=1)
    if since > today:
        since = today
    # Do not stretch older than the configured lookback floor.
    if since < floor:
        since = floor
        return since, (
            f"watermark {through.isoformat()}, clamped to lookback floor "
            f"{floor.isoformat()}"
        )
    return since, (
        f"resume after watermark {through.isoformat()} "
        f"(last success day {last_ok_day or 'unknown'})"
    )
