"""Exit 0 if scrape queue still has pending colleges; exit 1 when complete."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import project_paths  # noqa: F401

from faculty_db import connect, stats
from project_paths import resolve_db_path


def main() -> int:
    conn = connect(resolve_db_path())
    s = stats(conn)
    conn.close()
    pending = int(s.get("queue_pending", 0) or 0)
    return 0 if pending > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
