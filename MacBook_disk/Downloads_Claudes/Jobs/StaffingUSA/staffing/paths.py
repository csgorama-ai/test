"""Project paths — config, data, templates, and logs relative to repo root."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
TEMPLATES_DIR = PROJECT_ROOT / "templates"
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"


def resolve_config_path(name: str) -> Path:
    path = Path(name)
    return path if path.is_absolute() else CONFIG_DIR / path


def resolve_template_path(name: str) -> Path:
    path = Path(name)
    if path.is_absolute():
        return path
    nested = PROJECT_ROOT / path
    if nested.exists():
        return nested
    return TEMPLATES_DIR / path.name
