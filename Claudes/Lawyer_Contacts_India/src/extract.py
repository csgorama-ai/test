"""Contact extraction from a lawyer's own web pages (no network here): emails, Indian phone numbers, name / firm.
Used by run_cycle.py; unit-testable on saved HTML."""
from __future__ import annotations
import html as _html
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
# obfuscated: name [at] domain [dot] com, name(at)domain(dot)in, name AT domain DOT com
OBF_RE = re.compile(r"([A-Za-z0-9._%+-]{2,})\s*(?:\[|\(|\{)?\s*(?:at|@)\s*(?:\]|\)|\})?\s*([A-Za-z0-9-]{2,})"
                    r"\s*(?:\[|\(|\{)?\s*(?:dot|\.)\s*(?:\]|\)|\})?\s*([A-Za-z]{2,10})(?:\s*(?:\[|\(|\{)?\s*(?:dot|\.)\s*"
                    r"(?:\]|\)|\})?\s*([A-Za-z]{2,6}))?", re.I)
BAD_EMAIL = re.compile(r"\.(png|jpe?g|gif|webp|svg|css|js)$|@(example|domain|email|yourdomain|sentry|wixpress|"
                       r"sentry-next|godaddy|test)\.|^(name|your|email|user|info@example)", re.I)
# Indian numbers: mobile +91 / 0 / none + [6-9]XXXXXXXXX; landline 0XX-XXXXXXX(X) incl. STD codes
PHONE_RE = re.compile(r"(?<![\d/.-])(?:\+?91[\s.-]?|0)?(?:\(?0?\d{2,4}\)?[\s.-]?)?\d[\d\s.-]{6,13}\d(?![\d/.-])")
SKIP_TEXT = re.compile(r"(GST|GSTIN|CIN|PAN|Regd|Registration|Enrol+ment|Bar Council|Licence|License|Reg\. No|"
                       r"Pin ?code|PIN|ISBN|Fax)\s*[:#.-]?\s*$", re.I)


TLDS = {"com", "in", "org", "net", "co", "info", "biz", "law", "legal", "lawyer", "attorney", "io", "me", "uk", "us",
        "edu", "gov", "asia", "online", "site", "website", "pro", "associates", "partners", "llp"}


def clean_html(raw: str) -> tuple[str, str]:
    """(visible text, html with scripts/styles removed)"""
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw or "")
    text = _html.unescape(re.sub(r"<[^>]+>", " ", h))
    return re.sub(r"[ \t\r\f\v]+", " ", text), h


def emails(raw: str) -> list[str]:
    text, h = clean_html(raw)
    found = [m.lower() for m in EMAIL_RE.findall(h.replace("%40", "@"))]
    found += [m.lower() for m in re.findall(r"mailto:([^\"'?>\s]+)", raw or "", re.I)]
    for m in OBF_RE.finditer(text):
        # only clearly written-out addresses: '[at]' / '(at)' / ' at ' AND ' dot ' / '[dot]', ending in a real TLD
        g = m.group(0)
        if not (re.search(r"[\[(]\s*at\s*[\])]|\sat\s", g, re.I) and re.search(r"[\[(]\s*dot\s*[\])]|\sdot\s", g, re.I)):
            continue
        parts = [m.group(2), m.group(3)] + ([m.group(4)] if m.group(4) else [])
        if parts[-1].lower() not in TLDS:
            continue
        found.append(f"{m.group(1)}@{'.'.join(parts)}".lower())
    out = []
    for e in found:
        e = _html.unescape(e).strip(".,;:()[]<>\"'").lower()
        if EMAIL_RE.fullmatch(e) and not BAD_EMAIL.search(e) and e not in out and e.rsplit(".", 1)[-1] in TLDS:
            out.append(e)
    return out


def normalise_phone(s: str) -> str | None:
    d = re.sub(r"\D", "", s)
    if d.startswith("91") and len(d) == 12 and d[2] in "6789":
        return "+91" + d[2:]
    if d.startswith("0") and len(d) == 11 and d[1] in "6789":
        return "+91" + d[1:]
    if len(d) == 10 and d[0] in "6789":
        return "+91" + d
    if d.startswith("0") and 10 <= len(d) <= 12:             # landline with STD code: 0XX XXXXXXXX
        return "+91-" + d[1:]
    if d.startswith("91") and 11 <= len(d) <= 12 and d[2] not in "6789":
        return "+91-" + d[2:]
    return None


def phones(raw: str) -> list[str]:
    text, h = clean_html(raw)
    cands = [m for m in re.findall(r"tel:([+\d\s().-]{8,20})", raw or "", re.I)]
    cands += [re.sub(r"%20", " ", x) for x in re.findall(r"wa\.me/(\d{10,13})", raw or "")]
    cands += re.findall(r"api\.whatsapp\.com/send\?phone=(\d{10,13})", raw or "")
    for m in PHONE_RE.finditer(text):
        before = text[max(0, m.start() - 30):m.start()]
        if SKIP_TEXT.search(before):
            continue
        cands.append(m.group(0))
    out = []
    for c in cands:
        n = normalise_phone(c)
        if n and n not in out and not re.fullmatch(r"\+91-?(\d)\1{9}", n):
            out.append(n)
    return out[:6]


def title_name(raw: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", raw or "", re.S | re.I)
    t = _html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    m2 = re.search(r'property=["\']og:site_name["\'][^>]*content=["\']([^"\']+)', raw or "", re.I)
    return _html.unescape(m2.group(1).strip() if m2 else t)[:150]


def looks_like_lawyer(raw: str) -> bool:
    text, _ = clean_html(raw)
    return bool(re.search(r"\b(advocate|lawyer|attorney|law (firm|office|chambers)|legal (services|consultant)|"
                          r"solicitor|counsel|chambers|vakil)\b", text[:20000], re.I))


def contact_links(raw: str, base: str) -> list[str]:
    from urllib.parse import urljoin, urlparse
    host = urlparse(base).netloc.lower()
    out = []
    for href in re.findall(r"href=[\"']([^\"'#]+)", raw or "", re.I):
        u = urljoin(base, href)
        p = urlparse(u)
        if p.netloc.lower() != host or not p.scheme.startswith("http"):
            continue
        if re.search(r"contact|reach|about|team|our-?advocates|lawyers|attorneys|people|profile", p.path, re.I):
            u = u.split("?")[0].rstrip("/")
            if u not in out and u.rstrip("/") != base.rstrip("/"):
                out.append(u)
    out.sort(key=lambda u: (0 if re.search(r"contact", u, re.I) else 1, len(u)))
    return out
