"""Import college names + website URLs from AISHE scrape into local DB."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys

import ctypes
if sys.platform == "win32":
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        mode.value &= ~0x0040
        kernel32.SetConsoleMode(handle, mode)
    except:
        pass

from pathlib import Path

import project_paths  # noqa: F401

from email_extract import normalize_web_url
from faculty_db import connect, stats, upsert_colleges
from project_paths import (
    DEFAULT_SCRAPE_CONFIG,
    ensure_dirs,
    resolve_db_path,
    resolve_project_path,
)


def rows_from_aishe_db(
    aishe_db: Path,
    *,
    state: str | None = None,
    require_url: bool = True,
    limit: int | None = None,
) -> list[dict]:
    conn = sqlite3.connect(str(aishe_db))
    conn.row_factory = sqlite3.Row
    where = ["1=1"]
    params: list = []
    if require_url:
        where.append("web_url IS NOT NULL AND TRIM(web_url) != ''")
    if state:
        where.append("state = ?")
        params.append(state)
    sql = f"""
    SELECT aishe_code, name, state, district, web_url,
           college_type, university_name
    FROM colleges
    WHERE {' AND '.join(where)}
    ORDER BY aishe_code
    """
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    out = []
    for r in conn.execute(sql, params):
        out.append(
            {
                "aishe_code": r["aishe_code"],
                "name": r["name"],
                "state": r["state"],
                "district": r["district"],
                "web_url": normalize_web_url(r["web_url"]),
                "college_type": r["college_type"],
                "university_name": r["university_name"],
            }
        )
    conn.close()
    return out


def rows_from_csv(
    csv_path: Path,
    *,
    state: str | None = None,
    require_url: bool = True,
    limit: int | None = None,
) -> list[dict]:
    out: list[dict] = []
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row.get("aishe_code") or row.get("AISHE Code")
            name = row.get("name") or row.get("Name")
            st = row.get("state") or row.get("State")
            district = row.get("district") or row.get("District")
            web = row.get("web_url") or row.get("Web Url")
            ctype = row.get("college_type") or row.get("College Type")
            uni = row.get("university_name") or row.get("University Name")
            if not code or not name:
                continue
            if state and st != state:
                continue
            norm = normalize_web_url(web)
            if require_url and not norm:
                continue
            out.append(
                {
                    "aishe_code": code.strip(),
                    "name": name.strip(),
                    "state": st,
                    "district": district,
                    "web_url": norm,
                    "college_type": ctype,
                    "university_name": uni,
                }
            )
            if limit and len(out) >= limit:
                break
    return out


def main() -> int:
    ensure_dirs()
    cfg: dict = {}
    if DEFAULT_SCRAPE_CONFIG.is_file():
        cfg = json.loads(DEFAULT_SCRAPE_CONFIG.read_text(encoding="utf-8"))

    parser = argparse.ArgumentParser(
        description="Import AISHE colleges into faculty scrape database"
    )
    parser.add_argument(
        "--aishe-db",
        type=Path,
        default=None,
        help="Path to aishe_colleges.db (or set aishe_db in config)",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Optional CSV fallback (or set aishe_csv in config)",
    )
    parser.add_argument("--db", type=Path, default=None, help="Output faculty DB path")
    parser.add_argument("--state", type=str, default=None, help="Filter by state name")
    parser.add_argument("--limit", type=int, default=None, help="Import at most N colleges")
    parser.add_argument(
        "--include-no-url",
        action="store_true",
        help="Also import colleges without a website",
    )
    args = parser.parse_args()

    aishe_db_raw = args.aishe_db or cfg.get("aishe_db")
    if not aishe_db_raw:
        print("Set aishe_db in config/scrape_config.json or pass --aishe-db")
        return 1
    aishe_db = resolve_project_path(aishe_db_raw)
    out_db = resolve_db_path(args.db or cfg.get("db_path"))
    require_url = not args.include_no_url
    rows: list[dict] = []

    if Path(aishe_db).exists():
        print(f"Reading AISHE DB: {aishe_db}")
        rows = rows_from_aishe_db(
            Path(aishe_db),
            state=args.state,
            require_url=require_url,
            limit=args.limit,
        )
    else:
        csv_raw = args.csv or cfg.get("aishe_csv")
        if not csv_raw:
            print(f"No AISHE DB found at {aishe_db}")
            print("Set aishe_csv in config or pass --csv")
            return 1
        csv_path = resolve_project_path(csv_raw)
        if not csv_path.exists():
            print(f"No AISHE DB or CSV found. Tried:\n  {aishe_db}\n  {csv_path}")
            return 1
        print(f"AISHE DB missing; reading CSV: {csv_path}")
        rows = rows_from_csv(
            csv_path,
            state=args.state,
            require_url=require_url,
            limit=args.limit,
        )

    with_url = sum(1 for r in rows if r.get("web_url"))
    print(f"Loaded {len(rows)} colleges ({with_url} with usable web_url)")

    conn = connect(out_db)
    n = upsert_colleges(conn, rows)
    s = stats(conn)
    conn.close()
    print(f"Upserted {n} colleges into {out_db}")
    print("Stats:", s)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        import traceback
        traceback.print_exc()
        input("\n[FATAL ERROR] Press Enter to exit...")
