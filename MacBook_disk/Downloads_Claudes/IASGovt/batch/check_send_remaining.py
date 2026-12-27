"""Exit 0 if more officer emails can be sent; exit 1 if queue empty or daily cap reached."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import project_paths  # noqa: F401

from india_govt_db import connect_db, count_sendable_officers, count_sent_today
from project_paths import CONFIG_DIR, DEFAULT_DB


def day_window_utc(tz_name: str) -> tuple[str, str]:
    if (tz_name or "local").strip().lower() == "local":
        tz = datetime.now().astimezone().tzinfo
    else:
        tz = ZoneInfo(tz_name)
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    return (
        start.astimezone(timezone.utc).isoformat(),
        end.astimezone(timezone.utc).isoformat(),
    )


def main() -> int:
    path = CONFIG_DIR / "pipeline_config.json"
    cfg = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    daily_cap = int(cfg.get("daily_send_limit", 0))
    daily_tz = cfg.get("daily_limit_timezone", "local")

    conn = connect_db(DEFAULT_DB)
    ready = count_sendable_officers(conn)
    if ready <= 0:
        conn.close()
        return 1

    if daily_cap > 0:
        start_utc, end_utc = day_window_utc(daily_tz)
        sent_today = count_sent_today(conn, start_utc, end_utc)
        conn.close()
        if sent_today >= daily_cap:
            return 1
    else:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
