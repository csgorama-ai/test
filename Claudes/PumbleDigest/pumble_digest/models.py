"""Shared data structures."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30), "IST")

# Display / sort order. "closed" from older runs is read as "done".
STATUSES = ("blocked", "open", "in_progress", "unclear", "done", "cancelled")
ACTIVE = ("blocked", "open", "in_progress", "unclear")


@dataclass
class Message:
    id: str
    channel_id: str
    sender_id: str
    sender: str
    text: str
    ts: datetime  # timezone-aware, UTC
    timestamp_raw: str = ""
    thread_root_id: str = ""
    edited: bool = False
    deleted: bool = False
    has_files: bool = False

    def local(self, tz=IST) -> datetime:
        return self.ts.astimezone(tz)


@dataclass
class ActionItem:
    task: str
    owner: str
    due: str  # ISO date, free text, or ""
    source_message_id: str
    source_time: str
    source_sender: str
    confidence: str = "medium"  # low | medium | high
    topic: str = ""  # one-sentence summary of the discussion this action came from
    status: str = "unclear"  # one of STATUSES
    status_note: str = ""  # short evidence for the status
    raised_on: str = ""  # ISO date of the source message (IST)
    status_message_id: str = ""  # latest message that shows the current status
    status_updated_on: str = ""  # ISO date of that message (IST)
    days_open: int | None = None  # as_of - raised_on, for active items
    days_overdue: int | None = None  # as_of - due, when due is a past ISO date and the item is active
    channel: str = ""  # chat the action came from; set only in per-developer reports


@dataclass
class Digest:
    title: str
    period: str
    message_count: int
    participants: list[str]
    summary: str
    key_points: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)
    method: str = "heuristic"
    notes: list[str] = field(default_factory=list)
    requested_range: str = ""
    as_of: str = ""  # ISO date statuses and overdue days are measured against
    generated_at: str = ""  # "YYYY-MM-DD HH:MM IST"


def parse_ts(raw_iso: str | None, milli: int | float | None) -> datetime:
    """Prefer timestampMilli (unambiguous), fall back to ISO 8601 ('Z' = UTC)."""
    if milli is not None:
        try:
            return datetime.fromtimestamp(float(milli) / 1000.0, tz=timezone.utc)
        except (ValueError, OverflowError, OSError):
            pass
    if raw_iso:
        s = raw_iso.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    raise ValueError("message has neither timestamp nor timestampMilli")
