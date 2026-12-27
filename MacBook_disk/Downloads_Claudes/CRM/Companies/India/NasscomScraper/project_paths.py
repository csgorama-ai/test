"""Project directory layout for Nasscom scraper."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
BATCH_DIR = PROJECT_ROOT / "batch"
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
OUTPUT_DIR = PROJECT_ROOT / "output"
TOOLS_DIR = PROJECT_ROOT / "tools"
DEBUG_DIR = PROJECT_ROOT / "debug"

DEFAULT_DB = Path(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
LEGACY_DB  = Path(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
LINK_FILE = DATA_DIR / "link.txt"
LEGACY_LINK = PROJECT_ROOT / "link.txt"


def setup_import_paths() -> None:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


setup_import_paths()


def ensure_dirs() -> None:
    for d in (BATCH_DIR, DATA_DIR, LOGS_DIR, OUTPUT_DIR, TOOLS_DIR, DEBUG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def resolve_db_path(override: Path | str | None = None) -> Path:
    if override:
        path = Path(str(override))
        return path if path.is_absolute() else PROJECT_ROOT / path
    ensure_dirs()
    if DEFAULT_DB.is_file():
        return DEFAULT_DB
    if LEGACY_DB.is_file():
        LEGACY_DB.replace(DEFAULT_DB)
        for suffix in ("-wal", "-shm"):
            side = Path(str(LEGACY_DB) + suffix)
            if side.is_file():
                side.replace(Path(str(DEFAULT_DB) + suffix))
        return DEFAULT_DB
    return DEFAULT_DB


def resolve_link_file() -> Path:
    ensure_dirs()
    if LINK_FILE.is_file():
        return LINK_FILE
    if LEGACY_LINK.is_file():
        LEGACY_LINK.replace(LINK_FILE)
        return LINK_FILE
    return LINK_FILE
