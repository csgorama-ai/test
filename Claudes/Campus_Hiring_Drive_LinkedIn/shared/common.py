"""Minimal shared helpers for Campus Hiring Drive (date window + SQLite coverage). No email sending."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "campus_hiring.db"
MAX_WINDOW_DAYS = 5

EDGE_PATH_CANDIDATES = [
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),   # Mac (2026-12-21)
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]

# Mac (2026-12-21): the Windows version borrowed the LinkedIn project's Edge profile and SingleFile folder
# (C:\Users\sandeep\Downloads\Claudes\Linkedin_List_i_n_Google_Search\07_Automated_Search_Launcher).
# On the Mac this project has its own: SingleFile downloads inside the project, the Edge profile on the
# Mac's internal disk (browser profiles froze on the exFAT Seagate disk, 2026-12-15).
LINKEDIN_PROJECT = PROJECT_ROOT / "07_Automated_Search_Launcher"
LINKEDIN_07 = LINKEDIN_PROJECT
SINGLEFILE_DOWNLOADS = LINKEDIN_07 / "downloads"
LINKEDIN_EDGE_PROFILE = Path.home() / "Downloads" / "Claudes" / "Campus_Hiring_Drive" / "edge_profile"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect_db() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS covered_search_dates (
            search_date TEXT PRIMARY KEY,
            covered_at  TEXT NOT NULL,
            run_id      TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS search_runs (
            run_id      TEXT PRIMARY KEY,
            created_at  TEXT NOT NULL,
            after_date  TEXT NOT NULL,
            before_date TEXT NOT NULL,
            dates_json  TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def find_edge_path() -> Path:
    for path in EDGE_PATH_CANDIDATES:
        if path.exists():
            return path
    raise FileNotFoundError("Microsoft Edge was not found.")


def window_dates(today: Optional[date] = None) -> list[date]:
    today = today or date.today()
    return [today - timedelta(days=i) for i in range(MAX_WINDOW_DAYS, 0, -1)]


def uncovered_dates(conn: sqlite3.Connection, today: Optional[date] = None) -> list[date]:
    window = window_dates(today)
    rows = conn.execute("SELECT search_date FROM covered_search_dates").fetchall()
    covered = {r["search_date"] for r in rows}
    return [d for d in window if d.isoformat() not in covered]


def mark_dates_covered(conn: sqlite3.Connection, dates: Iterable[date], run_id: str) -> None:
    when = now_iso()
    for d in dates:
        conn.execute(
            """
            INSERT OR IGNORE INTO covered_search_dates(search_date, covered_at, run_id)
            VALUES (?, ?, ?)
            """,
            (d.isoformat(), when, run_id),
        )
    conn.commit()


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
