"""Minimal client for the Pumble API add-on (the same endpoints used in Swagger).

Auth is the `ApiKey` header. The key is read from the environment and is never
logged or written to disk.

Pagination: the published schema does not define where the next cursor is
returned, so we only follow a cursor the API explicitly provides. If none is
provided we say so instead of claiming the history is complete.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "https://pumble-api-keys.addons.marketplace.cake.com"
CURSOR_KEYS = ("nextCursor", "next_cursor", "cursor", "next", "nextPageToken")
CURSOR_HEADERS = ("X-Next-Cursor", "X-Cursor", "Next-Cursor")



# Mac (Sandeep's rule 2026-12-09): API reads at human speed, 6-15 s apart, one request at a time.
_LAST = [0.0]
def _pace() -> None:
    import os as _os, random as _r
    lo, hi = (float(x) for x in (_os.environ.get("PUMBLE_GAP") or "6,15").split(","))
    wait = _LAST[0] + _r.uniform(lo, hi) - time.time()
    if _LAST[0] and wait > 0:
        time.sleep(wait)
    _LAST[0] = time.time()

class PumbleError(RuntimeError):
    pass


class PumbleClient:
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, timeout: int = 30):  # noqa: D107
        if not api_key:
            raise PumbleError("PUMBLE_API_KEY is not set.")
        self._key = api_key
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None):
        qs = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v not in (None, "")})
        req = urllib.request.Request(
            f"{self.base}{path}" + (f"?{qs}" if qs else ""),
            headers={"ApiKey": self._key, "Accept": "application/json"},
        )
        _pace()
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    body = r.read().decode("utf-8")
                    return (json.loads(body) if body else None), dict(r.headers)
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                detail = e.read().decode("utf-8", "replace")[:300]
                hint = {401: " (check the API key)", 403: " (check channelId/access)"}.get(e.code, "")
                raise PumbleError(f"HTTP {e.code} on {path}{hint}: {detail}") from None
            except urllib.error.URLError as e:
                raise PumbleError(f"Network error on {path}: {e.reason}") from None
        raise PumbleError(f"Gave up on {path}")

    def list_users(self):
        return self._get("/listUsers")[0]

    def list_channels(self):
        return self._get("/listChannels")[0]

    def list_dms(self) -> list[dict]:
        """Return DIRECT conversations as [{id, users, name}]."""
        data = self.list_channels()
        items = data if isinstance(data, list) else (data or {}).get("channels", [])
        out = []
        for it in items:
            ch = it.get("channel", it)
            if str(ch.get("channelType", "")).upper() in ("DIRECT", "GROUP_DM", "GROUP"):
                users = it.get("users") or ch.get("users") or []
                ids = [u.get("id") if isinstance(u, dict) else u for u in users]
                out.append({"id": ch.get("id"), "users": ids, "type": ch.get("channelType")})
        return out

    def list_messages(self, channel_id: str, limit: int = 100, max_pages: int = 500, since_milli: int | None = None):
        """Page backwards (newest -> oldest) until the API says hasMoreBefore is false,
        or until a page reaches messages older than `since_milli`.

        Observed contract: `cursor` is a message ID, `strategy` is BEFORE|AFTER|AROUND,
        and the response is {"messages": [...], "hasMoreBefore": bool, "hasMoreAfter": bool}.
        Returns (raw_messages, notes).
        """
        notes: list[str] = []
        raw: list[dict] = []
        seen: set[str] = set()
        cursor = None
        complete = False
        for _ in range(max_pages):
            params = {"channelId": channel_id, "limit": limit}
            if cursor:
                params.update(cursor=cursor, strategy="BEFORE")
            data, _h = self._get("/listMessages", params)
            if isinstance(data, list):  # documented example shape: bare array, no paging info
                batch, more = data, None
            else:
                batch = (data or {}).get("messages", [])
                more = (data or {}).get("hasMoreBefore")
            fresh = [m for m in batch if m.get("id") not in seen]
            seen.update(m.get("id") for m in fresh)
            raw.extend(fresh)
            if more is None:
                notes.append("API gave no hasMoreBefore flag: history may be PARTIAL.")
                break
            if not more:
                complete = True
                break
            if not fresh:
                notes.append("Paging stalled (no new messages); stopping.")
                break
            oldest = min(fresh, key=lambda m: m["timestampMilli"])
            if since_milli is not None and oldest["timestampMilli"] < since_milli:
                notes.append(f"Fetched back to the start date ({len(raw)} messages).")
                break
            cursor = oldest["id"]
        else:
            notes.append(f"Stopped after {max_pages} pages: history may be PARTIAL.")
        if complete:
            notes.append(f"Reached the start of the conversation ({len(raw)} messages).")
        return raw, notes
    def fetch_thread_replies(self, channel_id: str, root_id: str):
        data, _ = self._get("/fetchThreadReplies", {"channelId": channel_id, "rootMessageId": root_id})
        return data if isinstance(data, list) else (data or {}).get("messages", [])

