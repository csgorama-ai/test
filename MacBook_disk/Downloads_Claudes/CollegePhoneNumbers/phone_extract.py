"""Indian phone numbers from college web pages, labelled mobile / landline / toll_free.

Sources on a page: tel: links, WhatsApp links (wa.me / api.whatsapp.com), and numbers
in the visible text. Numbers next to 'Fax' are skipped.

Classification (10-digit national number after dropping +91 / leading 0):
  - 1800 / 1860 + 7 digits                       -> toll_free
  - starts 1-5                                    -> landline (no mobile starts 1-5);
                                                     a bare 10-digit run starting 1-5 is skipped (IDs)
  - starts 9                                      -> mobile (no STD code starts 9)
  - starts 6-8: India numbering plan (phonenumbers) when it says mobile or fixed line
                (08772284588 is Tirupati 0877 -> landline); when it can't tell:
  - starts 6-8 written with an STD group          -> landline  (080-2345 6789, (0712) 2234567,
                                                                +91-80-23456789); subscriber part
                                                                must not start 0 / 1
  - starts 6-8 otherwise                          -> mobile
WhatsApp numbers are always mobile.
Page text that is a date, a session (2024-25), a decimal / score, or a landline without
0 / +91 (US numbers, table rows) is skipped.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Optional
from urllib.parse import parse_qs, unquote, urlparse

import phonenumbers
from phonenumbers import PhoneNumberType

_SCRIPT_STYLE_RE = re.compile(r"(?is)<(script|style|noscript|svg)\b.*?</\1>")
_TAG_RE = re.compile(r"<[^>]+>")
_TEL_RE = re.compile(r"""(?i)href\s*=\s*["']\s*tel:([^"']+)["']""")
_WA_RE = re.compile(r"""(?i)href\s*=\s*["'](https?://(?:wa\.me|api\.whatsapp\.com|web\.whatsapp\.com)/[^"']*)["']""")
# A run that looks like a phone: optional +91, digits with spaces / dashes / dots / brackets
_CANDIDATE_RE = re.compile(r"(?<![\w/=.])(\+?\s?\(?\d[\d\s\-().]{8,20}\d)(?![\w/])")
_FAX_RE = re.compile(r"fax\W{0,6}$", re.IGNORECASE)
_MOBILE_HINT_RE = re.compile(r"(mob|mobile|cell|whats\s?app|wa)\W{0,6}$", re.IGNORECASE)
# STD-style grouping: leading 0 or +91 then a 2-4 digit area code before a separator
_STD_GROUP_RE = re.compile(r"^\s*(?:\+?\s?91[\s\-.]*|\(?0)\(?(\d{2,4})\)?[\s\-.)]+(\d)")

# Not phones: dates (28-09-2026, 2024-09-01, 26.04.2024) and sessions (2024-25, 2025(2024-25)
_DATE_RE = re.compile(r"(?<!\d)(?:\d{1,2}[-./]\d{1,2}[-./](?:19|20)\d{2}|(?:19|20)\d{2}[-./]\d{1,2}[-./]\d{1,2})(?!\d)")
_YEAR_RANGE_RE = re.compile(r"(?<!\d)(?:19[5-9]\d|20[0-4]\d)\s*[-(/]\s*(?:19[5-9]\d|20[0-4]\d|\d{2})(?!\d)")
_PREFIX_RE = re.compile(r"^\s*(?:\+?\s?91|\+?\(?\s?0)")

MAX_PHONES_PER_PAGE = 12
# '08353 – 220089': en / em dashes and other hyphens -> '-'
_DASHES = str.maketrans({c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"})


def page_text(html: str) -> str:
    text = _SCRIPT_STYLE_RE.sub(" ", html or "")
    text = _TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", unescape(text)).translate(_DASHES)


def national_number(raw: str) -> tuple[str, str]:
    """('9860090620', '') or ('1800123456' ... , 'toll_free') or ('', '') if not an Indian number."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith(("1800", "1860")) and len(digits) == 11:
        return digits, "toll_free"
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) != 10 or digits[0] == "0":
        return "", ""
    if len(set(digits)) <= 2 or digits in "01234567890" or digits in "9876543210":
        return "", ""
    return digits, ""


def plan_type(national: str) -> str:
    """'mobile' / 'landline' from the India numbering plan, '' when it can't tell."""
    try:
        kind = phonenumbers.number_type(phonenumbers.parse(national, "IN"))
    except phonenumbers.NumberParseException:
        return ""
    return {PhoneNumberType.MOBILE: "mobile", PhoneNumberType.FIXED_LINE: "landline"}.get(kind, "")


def classify(raw: str, national: str, hint: str = "") -> str:
    if national[0] in "12345":
        return "landline"
    # No STD code starts with 9, so 9XXXXXXXXX is always a mobile
    if national[0] == "9":
        return "mobile"
    by_plan = plan_type(national)
    if by_plan:
        return by_plan
    if hint == "mobile":
        return "mobile"
    # 080-23456789 / +91-80-23456789 (area code then separator) is a landline;
    # +91 98600 90620 has no 2-4 digit group before a separator, so it stays mobile.
    # Landline subscriber numbers never start 0 / 1 (+91 898 000 2110 is a mobile)
    m = _STD_GROUP_RE.match(raw or "")
    if m and m.group(2) not in "01" and len(re.sub(r"\D", "", raw)) >= 11:
        return "landline"
    return "mobile"


def looks_like_text_phone(raw: str) -> bool:
    """False for numbers in page text that are dates, sessions, decimals / scores
    (89.40, 7.1.3) or tables of figures (84 82 80 95)."""
    if _DATE_RE.search(raw) or _YEAR_RANGE_RE.search(raw):
        return False
    # Dots: only +91.278.2568222 style; otherwise decimals / clause numbers
    if "." in raw and not re.match(r"^\s*\+\s?91", raw):
        return False
    groups = re.findall(r"\d+", _PREFIX_RE.sub("", raw))
    return len(groups) <= 3


def to_record(raw: str, source: str, context: str = "", hint: str = "") -> Optional[dict]:
    raw = (raw or "").translate(_DASHES)
    if source == "text" and not looks_like_text_phone(raw):
        return None
    national, special = national_number(raw)
    if not national:
        return None
    # Landlines are written with 0 / +91 or an area-code group; a bare 1001216639 is an ID
    if national[0] in "12345" and re.fullmatch(r"\d{10}", raw.strip()):
        return None
    # In page text a landline without 0 / +91 is a US number, a date or a table row
    if source == "text" and not special and national[0] in "12345" and not _PREFIX_RE.match(raw):
        return None
    if special == "toll_free":
        return {"phone": national, "display": raw.strip(), "type": "toll_free", "whatsapp": 0,
                "source": source, "context": context}
    phone_type = "mobile" if source == "whatsapp_link" else classify(raw, national, hint)
    return {"phone": f"+91{national}", "display": raw.strip(), "type": phone_type,
            "whatsapp": int(source == "whatsapp_link"), "source": source, "context": context}


def _whatsapp_number(url: str) -> str:
    parsed = urlparse(unescape(url))
    if parsed.netloc.lower().endswith("wa.me"):
        return unquote(parsed.path.strip("/").split("/", 1)[0])
    return (parse_qs(parsed.query).get("phone") or [""])[0]


def extract_phones(html: str) -> list[dict]:
    """Unique phone records from one page (tel: and WhatsApp links first, then text)."""
    found: dict[str, dict] = {}

    def add(rec: Optional[dict]) -> None:
        if not rec:
            return
        old = found.get(rec["phone"])
        if old is None:
            found[rec["phone"]] = rec
        elif rec["whatsapp"] and not old["whatsapp"]:
            old.update(whatsapp=1, type="mobile")

    for m in _WA_RE.finditer(html or ""):
        add(to_record(_whatsapp_number(m.group(1)), "whatsapp_link"))
    for m in _TEL_RE.finditer(html or ""):
        add(to_record(unquote(m.group(1)), "tel_link"))

    text = page_text(html)
    for m in _CANDIDATE_RE.finditer(text):
        before = text[max(0, m.start() - 25): m.start()]
        if _FAX_RE.search(before):
            continue
        if _DATE_RE.search(m.group(1)) or _YEAR_RANGE_RE.search(m.group(1)):
            continue
        context = text[max(0, m.start() - 40): m.end() + 20].strip()
        hint = "mobile" if _MOBILE_HINT_RE.search(before) else ""
        # '0712-2234567, 2234568' style lists: each part on its own
        for part in re.split(r"\s*[/,;]\s*", m.group(1)):
            add(to_record(part, "text", context, hint))
        if len(found) >= MAX_PHONES_PER_PAGE:
            break
    return list(found.values())
