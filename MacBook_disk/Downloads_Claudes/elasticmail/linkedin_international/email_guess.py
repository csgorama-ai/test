"""Guess work emails from LinkedIn person name + company domain.

Formats (configurable; defaults match the four requested patterns):

  firstname            → sandeep@company.com
  firstinitial.lastname → s.jain@company.com
  firstname.lastname   → sandeep.jain@company.com
  firstnamelastname    → sandeepjain@company.com   (no separator / no dot)
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

DEFAULT_FORMATS = (
    "firstname.lastname",
    "firstname",
    "firstinitial.lastname",
    "firstnamelastname",
)

_NON_NAME = re.compile(r"[^a-z\-'\s]+")
_MULTI_SPACE = re.compile(r"\s+")


def to_ascii(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text or "")
    return raw.encode("ascii", "ignore").decode("ascii")


def clean_domain(raw: str) -> str:
    d = re.sub(r"^https?://(www\.)?", "", (raw or "").strip(), flags=re.I)
    d = d.split("/")[0].strip().lower()
    if d.startswith("www."):
        d = d[4:]
    return d


def split_name(full_name: str) -> tuple[str, str]:
    """Return (first, last). Last is empty when only one token."""
    cleaned = to_ascii(full_name or "").lower().replace("_", " ")
    cleaned = _NON_NAME.sub(" ", cleaned)
    cleaned = _MULTI_SPACE.sub(" ", cleaned).strip()
    if not cleaned:
        return "", ""
    parts = [p for p in cleaned.replace("-", " ").split() if p and p not in {"dr", "mr", "mrs", "ms", "prof"}]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def build_email(first: str, last: str, domain: str, fmt: str) -> Optional[str]:
    f = (first or "").strip().lower()
    l = (last or "").strip().lower().split()[0] if last else ""
    domain = clean_domain(domain)
    if not f or not domain or "@" in domain:
        return None
    f = re.sub(r"[^a-z]", "", f)
    l = re.sub(r"[^a-z]", "", l)
    if not f:
        return None

    if fmt == "firstname":
        local = f
    elif fmt == "firstname.lastname":
        if not l:
            return None
        local = f"{f}.{l}"
    elif fmt == "firstinitial.lastname":
        if not l:
            return None
        local = f"{f[0]}.{l}"
    elif fmt == "firstnamelastname":
        if not l:
            return None
        local = f"{f}{l}"
    elif fmt == "firstname.lastinitial":
        if not l:
            return None
        local = f"{f}.{l[0]}"
    elif fmt == "firstinitiallastname":
        if not l:
            return None
        local = f"{f[0]}{l}"
    else:
        return None

    if len(local) < 2:
        return None
    return f"{local}@{domain}"


def candidate_emails(
    full_name: str,
    domain: str,
    formats: list[str] | tuple[str, ...] | None = None,
) -> list[tuple[str, str]]:
    """Return ordered [(format, email), ...] with duplicates removed."""
    first, last = split_name(full_name)
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for fmt in formats or DEFAULT_FORMATS:
        email = build_email(first, last, domain, fmt)
        if not email or email in seen:
            continue
        seen.add(email)
        out.append((fmt, email))
    return out
