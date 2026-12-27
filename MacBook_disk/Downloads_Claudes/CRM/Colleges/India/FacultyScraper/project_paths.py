"""Project directory layout for college faculty email scraper."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
BATCH_DIR = PROJECT_ROOT / "batch"
OUTPUT_DIR = PROJECT_ROOT / "output"

DEFAULT_DB = Path(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db")
DEFAULT_SCRAPE_CONFIG = CONFIG_DIR / "scrape_config.json"
SCRAPE_CONFIG_EXAMPLE = CONFIG_DIR / "scrape_config.example.json"

# Legacy DB path from first revision (root-level)
LEGACY_DB = PROJECT_ROOT / "faculty_emails.db"


def setup_import_paths() -> None:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


setup_import_paths()


def resolve_project_path(value: str | Path | None) -> Path:
    if value is None or str(value).strip() == "":
        return PROJECT_ROOT
    raw = str(value).strip().replace("\\", "/")
    # Remap legacy Windows Claudes roots (not absolute on macOS/Linux)
    for win_root in (
        "/Users/sandeepjain/Downloads/Claudes",
        "/Users/sandeepjain/Downloads/Claudes",
        "/Users/sandeepjain/Downloads/Claudes",
    ):
        if raw.lower().startswith(win_root.lower()):
            raw = "/Users/sandeepjain/Downloads/Claudes" + raw[len(win_root) :]
            break
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


def ensure_dirs() -> None:
    for d in (CONFIG_DIR, DATA_DIR, LOGS_DIR, BATCH_DIR, OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def resolve_db_path(override: Path | str | None = None) -> Path:
    """Prefer explicit path, then config default, then migrate legacy root DB."""
    if override:
        return resolve_project_path(override)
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
