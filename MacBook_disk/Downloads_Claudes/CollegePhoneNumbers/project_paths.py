"""Project directory layout for the India college phone number scraper."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
OUTPUT_DIR = PROJECT_ROOT / "output"
JOBS_DIR = PROJECT_ROOT.parent / "Jobs"
# email_extract.py (URL helpers) lives with the faculty email scraper
FACULTY_SCRAPER_DIR = PROJECT_ROOT.parent / "CRM" / "Colleges" / "India" / "FacultyScraper"

DEFAULT_DB = DATA_DIR / "college_phones.db"
DEFAULT_SCRAPE_CONFIG = CONFIG_DIR / "scrape_config.json"
# College list (read-only): AISHE colleges + websites
SOURCE_COLLEGES_DB = Path("/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db")


def setup_import_paths() -> None:
    """Project root first; Jobs/ (email_notify) and FacultyScraper (email_extract) after,
    so FacultyScraper's own project_paths never shadows this one."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    for path in (JOBS_DIR, FACULTY_SCRAPER_DIR):
        if str(path) not in sys.path:
            sys.path.append(str(path))


setup_import_paths()


def ensure_dirs() -> None:
    for d in (CONFIG_DIR, DATA_DIR, LOGS_DIR, OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def resolve_project_path(value: str | Path | None) -> Path:
    if value is None or str(value).strip() == "":
        return PROJECT_ROOT
    path = Path(str(value).strip())
    return path if path.is_absolute() else PROJECT_ROOT / path
