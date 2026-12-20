"""Project directory layout for the India college X (Twitter) handle finder."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
OUTPUT_DIR = PROJECT_ROOT / "output"
JOBS_DIR = PROJECT_ROOT.parent / "Jobs"

DEFAULT_DB = DATA_DIR / "college_x_handles.db"
DEFAULT_SEARCH_CONFIG = CONFIG_DIR / "search_config.json"
# College list (read-only): AISHE colleges + faculty emails
SOURCE_COLLEGES_DB = Path("/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db")


def setup_import_paths() -> None:
    """Project root and Jobs/ (multi_search, email_notify) on sys.path."""
    for path in (PROJECT_ROOT, JOBS_DIR):
        entry = str(path)
        if entry not in sys.path:
            sys.path.insert(0, entry)


setup_import_paths()


def ensure_dirs() -> None:
    for d in (CONFIG_DIR, DATA_DIR, LOGS_DIR, OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def resolve_project_path(value: str | Path | None) -> Path:
    if value is None or str(value).strip() == "":
        return PROJECT_ROOT
    path = Path(str(value).strip())
    return path if path.is_absolute() else PROJECT_ROOT / path
