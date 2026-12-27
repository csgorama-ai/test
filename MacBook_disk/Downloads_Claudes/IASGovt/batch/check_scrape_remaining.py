"""Exit 0 if scrape list has remaining orgs; exit 1 when complete."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import project_paths  # noqa: F401

from india_govt_db import connect_db, get_next_index
from project_paths import DATA_DIR, DEFAULT_DB


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", default="ug", choices=["ug", "sg"])
    args = parser.parse_args()

    if args.category == "sg":
        cache = DATA_DIR / "state_orgs.cache.json"
    else:
        cache = DATA_DIR / "central_orgs.cache.json"
    total = (
        len(json.loads(cache.read_text(encoding="utf-8"))["organizations"])
        if cache.is_file()
        else 1
    )
    conn = connect_db(DEFAULT_DB)
    idx = get_next_index(conn, category=args.category)
    conn.close()
    return 0 if idx < total else 1


if __name__ == "__main__":
    raise SystemExit(main())
