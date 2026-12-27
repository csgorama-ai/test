"""Load local settings/applicant without committing secrets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_settings() -> dict[str, Any]:
    local = ROOT / "config" / "settings.local.json"
    example = ROOT / "config" / "settings.example.json"
    path = local if local.exists() else example
    data = _read_json(path)
    data["_settings_path"] = str(path)
    data["_root"] = str(ROOT)
    return data


def load_applicant(settings: dict[str, Any]) -> dict[str, Any]:
    rel = settings.get("applicant_path") or "config/applicant.local.json"
    path = Path(rel)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        path = ROOT / "config" / "applicant.example.json"
    data = _read_json(path)
    data["_applicant_path"] = str(path)
    # Prefer Gmail mailbox address from email_config when applicant email missing/invalid
    email = (data.get("email") or "").strip()
    if not email or "@" not in email or email.isdigit() or email.upper() == "N/A":
        try:
            mailbox, _ = load_email_credentials(settings)
            data["email"] = mailbox
        except Exception:
            pass
    return data


def resolve_path(settings: dict[str, Any], key: str) -> Path:
    raw = settings.get(key) or ""
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return path


def load_email_credentials(settings: dict[str, Any]) -> tuple[str, str]:
    """Return (email, app_password) from Claudes Gmail config. Password never logged."""
    raw = settings.get("email_config_path") or ""
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        raise FileNotFoundError(f"email_config_path missing: {path}")
    cfg = _read_json(path)
    profiles = cfg.get("profiles") or {}
    if not profiles:
        raise ValueError(f"No profiles in {path}")
    email_addr, app_pw = next(iter(profiles.items()))
    return str(email_addr), str(app_pw).replace(" ", "")
