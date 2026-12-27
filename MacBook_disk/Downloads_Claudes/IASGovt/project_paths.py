"""Project directory layout for india.gov.in contact scraper."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
LIB_DIR = PROJECT_ROOT / "lib"
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
SCRIPTS_DIR = PROJECT_ROOT / "batch"
BATCH_DIR = SCRIPTS_DIR
TEMPLATES_DIR = PROJECT_ROOT / "templates"

DEFAULT_DB = DATA_DIR / "india_govt_contacts.db"
CENTRAL_ORGS_CACHE = DATA_DIR / "central_orgs.cache.json"
DEFAULT_SCRAPE_CONFIG = CONFIG_DIR / "scrape_config.json"
SCRAPE_CONFIG_EXAMPLE = CONFIG_DIR / "scrape_config.example.json"
DEFAULT_MAIL_CONFIG = CONFIG_DIR / "mail_config.json"
MAIL_CONFIG_EXAMPLE = CONFIG_DIR / "mail_config.example.json"
DEFAULT_PIPELINE_CONFIG = CONFIG_DIR / "pipeline_config.json"
PIPELINE_CONFIG_EXAMPLE = CONFIG_DIR / "pipeline_config.example.json"
BODY_TEMPLATES_DIR = TEMPLATES_DIR / "bodies"
SUBJECT_TEMPLATES_DIR = TEMPLATES_DIR / "subjects"

# Legacy names used by older scripts
DEFAULT_CONFIG = DEFAULT_SCRAPE_CONFIG
CONFIG_EXAMPLE = SCRAPE_CONFIG_EXAMPLE


def setup_import_paths() -> None:
    """Ensure project root and lib/ are on sys.path."""
    for path in (PROJECT_ROOT, LIB_DIR):
        entry = str(path)
        if entry not in sys.path:
            sys.path.insert(0, entry)


setup_import_paths()


def resolve_project_path(value: str) -> Path:
    path = Path((value or "").strip())
    if not path.parts:
        return PROJECT_ROOT
    return path if path.is_absolute() else PROJECT_ROOT / path
