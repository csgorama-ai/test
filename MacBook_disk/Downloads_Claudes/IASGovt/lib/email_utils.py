"""Normalize obfuscated government contact emails."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(
    r"[a-zA-Z0-9][a-zA-Z0-9._%+\-]*@[a-zA-Z0-9][a-zA-Z0-9.\-]*\.[a-zA-Z]{2,}"
)

_OBFUSCATION_REPLACEMENTS = (
    (re.compile(r"\[dot\]", re.I), "."),
    (re.compile(r"\[at\]", re.I), "@"),
    (re.compile(r"\s+dot\s+", re.I), "."),
    (re.compile(r"\s+at\s+", re.I), "@"),
    (re.compile(r"\s*\(\s*dot\s*\)\s*", re.I), "."),
    (re.compile(r"\s*\(\s*at\s*\)\s*", re.I), "@"),
)


def deobfuscate_email(raw: str | None) -> str | None:
    """Convert india.gov.in display forms like user[at]nic[dot]in to user@nic.in."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    for pattern, replacement in _OBFUSCATION_REPLACEMENTS:
        text = pattern.sub(replacement, text)
    text = re.sub(r"\s+", "", text)
    match = EMAIL_RE.search(text)
    if not match:
        return None
    return match.group(0).lower()


def title_text(value: object | None) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return str(value.get("en") or value.get("hi") or "").strip()
    return str(value).strip()
