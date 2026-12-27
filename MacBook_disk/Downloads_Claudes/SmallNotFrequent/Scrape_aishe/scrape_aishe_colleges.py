"""
Scrape college directory data from the AISHE Higher Education Institution Directory.

The site loads list data via an encrypted query to pdf.aishe.nic.in; this script uses
Playwright to load the same page the browser would and intercepts the JSON response,
then stores rows in SQLite. Every run resumes from the last saved position unless you
pass --reset. The full list is cached on disk so later runs skip the browser.

Source page: https://dashboard.aishe.gov.in/hedirectory/#/hedirectory/collegeDetails/C/1
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from college_emails import init_email_tables

BASE_DIR = Path(__file__).resolve().parent
START_URL = (
    "https://dashboard.aishe.gov.in/hedirectory/#/hedirectory/collegeDetails/C/1"
)
MAX_ROWS = 100
BATCH_SIZE = 100
OUT_DB = BASE_DIR / "aishe_colleges.db"
CACHE_JSON = BASE_DIR / "aishe_college_list.cache.json"
LEGACY_STATE_JSON = BASE_DIR / "aishe_scrape.state.json"
LEGACY_CSV = BASE_DIR / "aishe_colleges.csv"

META_KEY_NEXT_INDEX = "next_index"


def record_from_dto(d: dict) -> dict[str, str]:
    """Map one institutionDirectoryDto item to a DB row dict."""
    inst_type = (d.get("institutionType") or "").strip()
    return {
        "aishe_code": (d.get("aisheCode") or "").strip(),
        "name": d.get("name") or "",
        "state": d.get("stateName") or "",
        "district": d.get("districtName") or "",
        "web_url": d.get("webSite") or "",
        "year_of_establishment": str(d.get("yearOfEstablishment") or ""),
        "location": d.get("location") or "",
        "college_type": inst_type,
        "management": d.get("manegement") or "",
        "affiliated_institution_type": inst_type,
        "university_name": (d.get("universityName") or "").strip(),
        "affiliated_university_id": (d.get("universityId") or "").strip(),
        "university_type": (d.get("universityType") or "").strip(),
    }


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scrape_meta (
            key TEXT PRIMARY KEY,
            value INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS colleges (
            aishe_code TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT '',
            district TEXT NOT NULL DEFAULT '',
            web_url TEXT NOT NULL DEFAULT '',
            year_of_establishment TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            college_type TEXT NOT NULL DEFAULT '',
            management TEXT NOT NULL DEFAULT '',
            affiliated_institution_type TEXT NOT NULL DEFAULT '',
            university_name TEXT NOT NULL DEFAULT '',
            affiliated_university_id TEXT NOT NULL DEFAULT '',
            university_type TEXT NOT NULL DEFAULT '',
            scraped_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    init_email_tables(conn)


def connect_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    init_db(conn)
    return conn


def get_next_index(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM scrape_meta WHERE key = ?",
        (META_KEY_NEXT_INDEX,),
    ).fetchone()
    return int(row["value"]) if row else 0


def set_next_index(conn: sqlite3.Connection, index: int) -> None:
    conn.execute(
        """
        INSERT INTO scrape_meta (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (META_KEY_NEXT_INDEX, index),
    )
    conn.commit()


def count_colleges(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM colleges").fetchone()
    return int(row["n"])


def migrate_legacy_progress(conn: sqlite3.Connection) -> None:
    """Pick up progress from older CSV/state files when the DB is new."""
    if get_next_index(conn) > 0 or count_colleges(conn) > 0:
        return

    if LEGACY_STATE_JSON.is_file():
        try:
            data = json.loads(LEGACY_STATE_JSON.read_text(encoding="utf-8"))
            idx = int(data.get("next_index", 0))
            if idx > 0:
                set_next_index(conn, idx)
                print(f"Migrated resume index {idx} from {LEGACY_STATE_JSON.name}")
                return
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    if LEGACY_CSV.is_file():
        import csv

        with LEGACY_CSV.open(encoding="utf-8-sig", newline="") as f:
            row_count = sum(1 for _ in csv.DictReader(f))
        if row_count > 0:
            set_next_index(conn, row_count)
            print(
                f"Migrated resume index {row_count} from existing {LEGACY_CSV.name} "
                "(row count; DB rows may still be inserted on next run)."
            )


def insert_colleges(conn: sqlite3.Connection, dtos: list[dict]) -> int:
    sql = """
        INSERT OR IGNORE INTO colleges (
            aishe_code, name, state, district, web_url, year_of_establishment,
            location, college_type, management, affiliated_institution_type,
            university_name, affiliated_university_id, university_type
        ) VALUES (
            :aishe_code, :name, :state, :district, :web_url, :year_of_establishment,
            :location, :college_type, :management, :affiliated_institution_type,
            :university_name, :affiliated_university_id, :university_type
        )
    """
    inserted = 0
    for d in dtos:
        rec = record_from_dto(d)
        if not rec["aishe_code"]:
            continue
        cur = conn.execute(sql, rec)
        if cur.rowcount:
            inserted += 1
    conn.commit()
    return inserted


def load_cached_rows() -> list[dict] | None:
    if not CACHE_JSON.is_file():
        return None
    payload = json.loads(CACHE_JSON.read_text(encoding="utf-8"))
    rows = payload.get("institutionDirectoryDto")
    if not isinstance(rows, list):
        raise RuntimeError(f"Unexpected cache shape: {list(payload.keys())}")
    return rows


def save_cache(rows: list[dict]) -> None:
    CACHE_JSON.write_text(
        json.dumps({"institutionDirectoryDto": rows}, ensure_ascii=False),
        encoding="utf-8",
    )


async def fetch_college_list_json() -> list[dict]:
    captured: list[bytes] = []

    async def handle_route(route, request):
        if "getCollegeList" in request.url:
            resp = await route.fetch()
            body = await resp.body()
            captured.append(body)
            await route.fulfill(status=resp.status, headers=resp.headers, body=body)
        else:
            await route.continue_()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            ignore_https_errors=True,
        )
        page = await context.new_page()
        await page.route("**/*", handle_route)
        await page.goto(START_URL, wait_until="networkidle", timeout=120_000)
        await page.wait_for_timeout(3000)
        await browser.close()

    if not captured:
        raise RuntimeError(
            "No getCollegeList response captured. The site layout or API may have changed."
        )

    payload = json.loads(captured[0].decode("utf-8"))
    rows = payload.get("institutionDirectoryDto")
    if not isinstance(rows, list):
        raise RuntimeError(f"Unexpected JSON shape: {list(payload.keys())}")
    return rows


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Scrape AISHE college directory to SQLite (always resumable)."
    )
    p.add_argument(
        "--refresh",
        action="store_true",
        help="Re-download the full college list via browser and update the cache.",
    )
    p.add_argument(
        "--reset",
        action="store_true",
        help="Delete the database and start from the beginning.",
    )
    p.add_argument(
        "--max-rows",
        type=int,
        default=MAX_ROWS,
        metavar="N",
        help=(
            f"Stop after N colleges from the list are processed "
            f"(default: {MAX_ROWS}; use 0 for no limit)."
        ),
    )
    p.add_argument(
        "--batch",
        type=int,
        default=BATCH_SIZE,
        metavar="N",
        help=f"Colleges to process per run (default: {BATCH_SIZE}).",
    )
    p.add_argument(
        "--db",
        type=Path,
        default=OUT_DB,
        metavar="PATH",
        help=f"SQLite database path (default: {OUT_DB.name}).",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    batch_size = max(1, args.batch)
    max_rows = args.max_rows
    db_path: Path = args.db.resolve()

    if args.reset and db_path.is_file():
        db_path.unlink()
        print(f"Reset: deleted {db_path.name}")

    try:
        conn = connect_db(db_path)
        if not args.reset:
            migrate_legacy_progress(conn)

        start_index = get_next_index(conn)
        limit = max_rows if max_rows > 0 else None

        if limit is not None and start_index >= limit:
            total = count_colleges(conn)
            print(
                f"Already complete: list index {start_index} (limit {limit}). "
                f"{total} row(s) in database. Use --reset or --max-rows 0 to continue."
            )
            conn.close()
            return 0

        rows: list[dict] | None = None
        if args.refresh or not CACHE_JSON.is_file():
            print("Fetching college list via browser (this may take ~30–60s)...")
            rows = asyncio.run(fetch_college_list_json())
            save_cache(rows)
            print(f"Cached {len(rows)} colleges to {CACHE_JSON.name}")
        else:
            rows = load_cached_rows()
            print(f"Using cached list ({len(rows)} colleges) from {CACHE_JSON.name}")

        if rows is None:
            raise RuntimeError("No college list available.")

        end_index = start_index + batch_size
        if limit is not None:
            end_index = min(end_index, limit)
        end_index = min(end_index, len(rows))

        if end_index <= start_index:
            print("Nothing left to process.")
            conn.close()
            return 0

        slice_rows = rows[start_index:end_index]
        inserted = insert_colleges(conn, slice_rows)
        skipped = len(slice_rows) - inserted
        set_next_index(conn, end_index)
        total = count_colleges(conn)
        conn.close()

        print(
            f"Inserted {inserted} new row(s) into {db_path.name} "
            f"(list indices {start_index}–{end_index - 1}; "
            f"resume index now {end_index}; {total} total in DB)."
        )
        if skipped:
            print(f"Skipped {skipped} row(s) already present (same AISHE code).")

        remaining = None
        if limit is not None:
            remaining = limit - end_index
            if remaining > 0:
                print(f"Run again to continue ({remaining} until limit).")
            else:
                print("Reached row limit.")
        elif end_index < len(rows):
            print(f"Run again to continue ({len(rows) - end_index} remaining in list).")
        else:
            print("Processed entire cached list.")
    except Exception as e:
        print("Error:", e, file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
