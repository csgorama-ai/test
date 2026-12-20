"""Shared helpers for the SmartRecruiters project.

Applicant details and the CV are read from the Workday project (ATS\\) so personal data
lives in one place only. Nothing secret is copied into this folder.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
LOGS = ROOT / "logs"
DB_PATH = DATA / "ats_smartrecruiters.db"

for _d in (DATA, LOGS):
    _d.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def load_settings() -> dict:
    return json.loads((CONFIG / "settings.json").read_text(encoding="utf-8"))


def load_companies() -> dict:
    return json.loads((CONFIG / "companies.json").read_text(encoding="utf-8"))


def _workday_root(settings: dict) -> Path:
    return (ROOT / settings.get("applicant_source_dir", "..")).resolve()


def load_applicant(settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    path = _workday_root(settings) / "config" / "applicant.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["_cv_abspath"] = str((_workday_root(settings) / data["cv_path"]).resolve())
    return data


def split_phone(raw: str, default_cc: str = "91") -> tuple[str, str]:
    """Return (country_code_digits, national_number)."""
    digits = re.sub(r"\D", "", raw or "")
    if raw and raw.strip().startswith("+") and len(digits) > 10:
        return digits[: len(digits) - 10], digits[-10:]
    if len(digits) > 10 and digits.startswith(default_cc):
        return default_cc, digits[len(default_cc):]
    return default_cc, digits[-10:]


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS sr_companies (
            company_id TEXT PRIMARY KEY,
            name TEXT,
            total_postings INTEGER,
            checked_at TEXT,
            status TEXT DEFAULT 'ok',      -- ok | invalid | blocked
            note TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS sr_jobs (
            job_url TEXT PRIMARY KEY,       -- public posting page
            apply_url TEXT,                 -- oneclick-ui apply form
            company_id TEXT,
            posting_id TEXT,
            title TEXT,
            location TEXT,
            country TEXT,
            released TEXT,
            status TEXT DEFAULT 'pending',  -- pending | applied | dry_run_ok | needs_review | captcha | failed | skipped
            note TEXT DEFAULT '',
            updated_at TEXT
        );
        """
    )
    return con


def set_job_status(con: sqlite3.Connection, job_url: str, status: str, note: str = "") -> None:
    con.execute(
        "UPDATE sr_jobs SET status=?, note=?, updated_at=? WHERE job_url=?",
        (status, note[:500], now(), job_url),
    )
    con.commit()
