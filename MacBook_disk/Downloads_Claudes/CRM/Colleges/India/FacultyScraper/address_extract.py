"""Pull Indian postal address fragments (esp. PIN) from college HTML."""

from __future__ import annotations

import re
import sqlite3
from html import unescape
from typing import Any, Optional

# India PIN: 6 digits, first digit 1-9
PIN_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
ADDRESS_LABEL_RE = re.compile(
    r"(?:postal\s*address|registered\s*office|correspondence\s*address|"
    r"contact\s*address|office\s*address|\baddress\b)\s*[:\-–]?\s*",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\f\v]+")
BLANK_RE = re.compile(r"\n{3,}")


def html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", html or "")
    text = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = re.sub(r"(?i)</div\s*>", "\n", text)
    text = re.sub(r"(?i)</li\s*>", "\n", text)
    text = TAG_RE.sub(" ", text)
    text = unescape(text)
    text = text.replace("\xa0", " ").replace("\r", "\n")
    text = WS_RE.sub(" ", text)
    text = BLANK_RE.sub("\n\n", text)
    return text.strip()


def _clean_street(raw: str, college_name: str = "", district: str = "", state: str = "") -> str:
    line = WS_RE.sub(" ", (raw or "").strip(" ,;|\t"))
    if not line:
        return ""
    # Drop leading labels
    line = re.sub(r"^(?:address|postal\s*address|location)\s*[:\-–]\s*", "", line, flags=re.I)
    # Remove college name / place tokens if duplicated
    for token in (college_name, district, state):
        t = (token or "").strip()
        if len(t) >= 4 and t.lower() in line.lower():
            # keep street parts; only strip exact trailing ", District"
            line = re.sub(re.escape(t), " ", line, flags=re.I)
    line = WS_RE.sub(" ", line).strip(" ,;|")
    # Too short / junk
    if len(line) < 8:
        return ""
    if re.fullmatch(r"[\d\s\-–]+", line):
        return ""
    return line[:180]


def extract_address_from_text(
    text: str,
    *,
    college_name: str = "",
    district: str = "",
    state: str = "",
) -> dict[str, Any]:
    """Best-effort street + PIN from page text."""
    pin = ""
    street = ""
    pins = PIN_RE.findall(text or "")
    # Prefer PIN near an Address: label
    best_pin = ""
    best_street = ""
    for m in ADDRESS_LABEL_RE.finditer(text or ""):
        window = text[m.end() : m.end() + 280]
        pm = PIN_RE.search(window)
        if pm:
            best_pin = pm.group(1)
            before = window[: pm.start()]
            # take last 1–2 lines / comma chunks as street
            chunk = before.replace("\n", ", ")
            chunk = re.sub(r"\s*,\s*", ", ", chunk)
            parts = [p.strip() for p in chunk.split(",") if p.strip()]
            # drop trailing state/district words
            while parts and parts[-1].lower() in {
                (district or "").lower(),
                (state or "").lower(),
                "india",
            }:
                parts.pop()
            best_street = _clean_street(", ".join(parts[-3:]), college_name, district, state)
            break
    if best_pin:
        pin = best_pin
        street = best_street
    elif pins:
        # Fallback: first PIN + text immediately before it
        pm = PIN_RE.search(text or "")
        if pm:
            pin = pm.group(1)
            before = text[max(0, pm.start() - 200) : pm.start()]
            chunk = before.replace("\n", ", ")
            parts = [p.strip() for p in re.split(r"[,|\n]", chunk) if p.strip()]
            while parts and parts[-1].lower() in {
                (district or "").lower(),
                (state or "").lower(),
                "india",
                "pin",
                "pincode",
                "pin code",
            }:
                parts.pop()
            street = _clean_street(", ".join(parts[-3:]), college_name, district, state)

    return {"street_line": street, "pin": pin}


def extract_address_from_html(
    html: str,
    *,
    college_name: str = "",
    district: str = "",
    state: str = "",
) -> dict[str, Any]:
    return extract_address_from_text(
        html_to_text(html),
        college_name=college_name,
        district=district,
        state=state,
    )


def pick_phone_for_college(phones_conn: Optional[sqlite3.Connection], aishe_code: str) -> str:
    """Prefer landline, then mobile, from CollegePhoneNumbers DB."""
    if phones_conn is None or not aishe_code:
        return ""
    try:
        row = phones_conn.execute(
            """
            SELECT phone, phone_type FROM college_phones
            WHERE aishe_code = ?
            ORDER BY CASE phone_type
                WHEN 'landline' THEN 0
                WHEN 'mobile' THEN 1
                ELSE 2 END, id ASC
            LIMIT 1
            """,
            (aishe_code,),
        ).fetchone()
    except Exception:
        return ""
    if not row:
        return ""
    return (row[0] or "").strip()
