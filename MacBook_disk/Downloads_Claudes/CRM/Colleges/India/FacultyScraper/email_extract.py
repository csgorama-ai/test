"""URL helpers and email extraction from HTML."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from typing import Optional
from urllib.parse import urljoin, urlparse, urlunparse

EMAIL_RE = re.compile(
    r"(?i)(?:mailto:)?([a-z0-9][a-z0-9._%+\-]*@[a-z0-9][a-z0-9.\-]*\.[a-z]{2,})",
)

# Obfuscations like name [at] domain [dot] ac [dot] in
OBFUSCATED_RE = re.compile(
    r"(?i)\b([a-z0-9][a-z0-9._%+\-]{0,64})\s*"
    r"(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}|\[\s*@\s*\]|(?<![a-z0-9])at(?![a-z0-9])|@)\s*"
    r"([a-z0-9][a-z0-9\-]*(?:\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|\[\s*\.\s*\]|(?<![a-z0-9])dot(?![a-z0-9])|\.)\s*[a-z0-9][a-z0-9\-]*){1,6})",
)

# Normalize display forms before EMAIL_RE scan
_OBFUSCATION_REPLACEMENTS = (
    (re.compile(r"\[dot\]", re.I), "."),
    (re.compile(r"\[at\]", re.I), "@"),
    (re.compile(r"\{dot\}", re.I), "."),
    (re.compile(r"\{at\}", re.I), "@"),
    (re.compile(r"\[\s*\.\s*\]"), "."),
    (re.compile(r"\[\s*@\s*\]"), "@"),
    (re.compile(r"\s*\(\s*dot\s*\)\s*", re.I), "."),
    (re.compile(r"\s*\(\s*at\s*\)\s*", re.I), "@"),
    (re.compile(r"&#0*64;", re.I), "@"),
    (re.compile(r"&#x0*40;", re.I), "@"),
    (re.compile(r"&#0*46;", re.I), "."),
    (re.compile(r"&#x0*2e;", re.I), "."),
    (re.compile(r"\s+dot\s+", re.I), "."),
    (re.compile(r"\s+at\s+", re.I), "@"),
)

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

# Paths / link text that often hold faculty contacts
FACULTY_PATH_HINTS = (
    "faculty",
    "staff",
    "people",
    "directory",
    "teacher",
    "professor",
    "department",
    "dept",
    "academic",
    "profile",
    "our-team",
    "ourteam",
    "team",
    "contact",
    "about-us",
    "aboutus",
    "personnel",
    "employees",
    "human-resource",
    "hr",
)

FACULTY_LINK_TEXT = re.compile(
    r"(?i)\b("
    r"faculty|staff|teachers?|professors?|people|directory|"
    r"departments?|academics?|contact\s*us|about\s*us|"
    r"our\s*team|profiles?|personnel"
    r")\b"
)

GENERIC_LOCAL_PARTS = frozenset(
    {
        "info",
        "admin",
        "administrator",
        "webmaster",
        "webadmin",
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "support",
        "help",
        "helpdesk",
        "enquiry",
        "inquiry",
        "enquiries",
        "contact",
        "office",
        "mail",
        "email",
        "sales",
        "marketing",
        "careers",
        "jobs",
        "hr",
        "admission",
        "admissions",
        "library",
        "exam",
        "exams",
        "accounts",
        "account",
        "finance",
        "store",
        "storekeeper",
        "purchase",
        "hostel",
        "security",
        "feedback",
        "grievance",
        "complaints",
        "complaint",
        "newsletter",
        "news",
        "press",
        "media",
        "alumni",
        "iqac",
        "naac",
        "aicte",
        "ugc",
        "registrar",
        "principal",
        "director",
        "vc",
        "vicechancellor",
        "vice-chancellor",
        "dean",
        "tpo",
        "placement",
        "placements",
        "cdc",
        "coe",
        "controller",
        "server",
    }
)

FAKE_DOMAINS = frozenset(
    {
        "example.com",
        "example.org",
        "domain.com",
        "email.com",
        "yourdomain.com",
        "college.edu",
        "sentry.io",
        "wixpress.com",
        "squarespace.com",
        "cloudflare.com",
        "schema.org",
        "w3.org",
        "googleapis.com",
        "gstatic.com",
        "google.com",
        "facebook.com",
        "twitter.com",
        "linkedin.com",
        "instagram.com",
        "youtube.com",
        "gravatar.com",
        "jquery.com",
        "github.com",
        "placeholder.com",
        "sentry-next.wixpress.com",
        "ion.this",
        "or.useragent",
        "ion.it",
        "ion.in",
        "sapp.com",
        "whatsapp.com",
        "wa.me",
        "ic.com",
        "rediffmail.com",
        "e-container.site",
        "e-containers.site",
        "single-post.site",
        "e.single-post.site",
        "hotjar.com",
        "ic.hotjar.com",
        "ic-render.de",
        "mysite.com",
        "parastorage.com",
        "your-domain.com",
        "test.com",
        "adityatekkali.edu.in",
        "uniqueschools.ie",
    }
)

# Campaign / scrape ignore lists (aligned with NasscomScraper rules).
IGNORE_SUBSTRINGS = (
    "website",
    "facebook",
    "wordpress",
    "wix",
    "wixst",
    "wixstatic",
    "wixpress",
    "parastorage",
    "webmaster",
    "hostmaster",
    "postmaster",
    "sysadmin",
    "technical",
    "developer",
    "webadmin",
    "devops",
    "gravatar",
    "secure.grav",
    "elementor",
    "template",
    "theme",
    "plugin",
    "dummy",
    "fake",
    "sample",
    "demo",
    "noreply",
    "no-reply",
    "donotreply",
    "daemon",
    "bounce",
    "mailer",
    "spam",
    "mysite",
    "squarespace",
    "sentry",
    "cloudflare",
    "static.wix",
    "staticorigin",
    "locale-d@",
    "helpdesk",
    "e-container",
    "e-containers",
    "single-post",
    "hotjar",
    "ic-render",
)

NOISE_TECH_LOCALS = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "mailer-daemon",
        "postmaster",
        "webmaster",
        "hostmaster",
        "abuse",
        "spam",
        "dummy",
        "fake",
        "example",
        "sample",
        "demo",
        "test",
        "username",
        "user",
        "email",
        "name",
        "technical",
        "tech",
        "techsupport",
        "tech-support",
        "itsupport",
        "it-support",
        "sysadmin",
        "sys-admin",
        "root",
        "devops",
        "developer",
        "developers",
        "webadmin",
        "web-admin",
        "cdn",
        "api",
    }
)

IGNORE_PATTERNS = (
    re.compile(r"^[a-f0-9]{24,}@", re.I),
    re.compile(r"your-?domain", re.I),
    re.compile(r"your-?site", re.I),
    re.compile(r"your-?email", re.I),
    re.compile(r"example\.", re.I),
    re.compile(r"wixst@", re.I),
    re.compile(r"@ic\.parastorage\.", re.I),
    re.compile(r"^(static|music|video|staticorigin|locale)[._\-]", re.I),
    re.compile(r"^(you|me|your|name|email|username|user|someone|anybody)@", re.I),
    re.compile(r"@e-containers?\.site$", re.I),
    re.compile(r"@(?:[\w-]+\.)?single-post\.site$", re.I),
    re.compile(r"@[\w.-]*container[\w.-]*\.site$", re.I),
    re.compile(r"(?:^|[._\-])separ@", re.I),
    re.compile(r"^full-width-content\.", re.I),
)

TECH_LOCAL_PREFIXES = (
    "static.",
    "staticorigin.",
    "music.",
    "video.",
    "locale-",
    "locale.",
    "wixst",
    "wix.",
    "tech.",
    "technical.",
    "devops.",
    "cdn.",
    "api.",
)

ALLOWED_PERSONAL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "yahoo.in",
        "yahoo.co.uk",
        "ymail.com",
        "rocketmail.com",
    }
)

# Reject emails whose public suffix is not a real-looking TLD (cuts JS/CSS noise).
ALLOWED_TLDS = frozenset(
    {
        "com",
        "org",
        "net",
        "edu",
        "gov",
        "ac",
        "in",
        "co",
        "info",
        "biz",
        "io",
        "ai",
        "me",
        "us",
        "uk",
        "au",
        "ca",
        "de",
        "fr",
        "jp",
        "nz",
        "za",
        "nic",
        "ernet",
        "res",
        "mil",
        "int",
        "name",
        "pro",
        "asia",
        "online",
        "site",
        "website",
        "school",
        "college",
        "university",
        "live",
        "mail",
        "email",
        "yahoo",
        "gmail",
        "outlook",
        "hotmail",
        "rediffmail",
        "icloud",
    }
)

JS_CSS_LOCALS = frozenset(
    {
        "transform",
        "transition",
        "animation",
        "opacity",
        "document",
        "window",
        "navigator",
        "navig",
        "educ",
        "function",
        "return",
        "typeof",
        "undefined",
        "null",
        "true",
        "false",
        "const",
        "var",
        "let",
        "import",
        "export",
        "default",
        "class",
        "style",
        "script",
        "http",
        "https",
        "www",
        "found",
        "chat",
        "font",
        "color",
        "background",
        "margin",
        "padding",
        "width",
        "height",
        "display",
        "position",
        "absolute",
        "relative",
        "click",
        "hover",
        "focus",
    }
)

EXT_SKIP = (
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".rar",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".webp",
    ".mp4",
    ".mp3",
    ".css",
    ".js",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
)


@dataclass
class ExtractedEmail:
    email: str
    name: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    source_url: str = ""
    page_kind: str = "unknown"


@dataclass
class PageLinks:
    faculty_urls: list[str] = field(default_factory=list)
    other_urls: list[str] = field(default_factory=list)


def normalize_web_url(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    url = raw.strip()
    if not url or url.lower() in {"na", "n/a", "nil", "-", "none", "null"}:
        return None
    if "://" not in url:
        url = "http://" + url
    parsed = urlparse(url)
    if not parsed.netloc or "." not in parsed.netloc:
        return None
    # Drop fragments; keep path
    cleaned = urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", "", "", "")
    )
    return cleaned


def same_registrable_host(base: str, candidate: str) -> bool:
    try:
        b = urlparse(base).netloc.lower().removeprefix("www.")
        c = urlparse(candidate).netloc.lower().removeprefix("www.")
    except Exception:
        return False
    if not b or not c:
        return False
    return c == b or c.endswith("." + b) or b.endswith("." + c)


def classify_page(url: str, link_text: str = "") -> str:
    blob = f"{url} {link_text}".lower()
    if any(h in blob for h in ("faculty", "professor", "teacher", "staff", "people", "directory", "profile")):
        return "faculty"
    if any(h in blob for h in ("department", "dept", "academic")):
        return "department"
    if "contact" in blob:
        return "contact"
    if "about" in blob:
        return "about"
    return "other"


def is_faculty_candidate_url(url: str, link_text: str = "") -> bool:
    kind = classify_page(url, link_text)
    return kind in {"faculty", "department", "contact", "about"}


def _tld_ok(domain: str) -> bool:
    parts = [p for p in domain.split(".") if p]
    if len(parts) < 2:
        return False
    # Every label must be alphanumeric / hyphen; last 1–2 labels must be known TLDs
    for p in parts:
        if not re.fullmatch(r"[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?", p):
            return False
    # Require the rightmost label to be an allowed TLD; for multi-part
    # public suffixes like ac.in / co.in / edu.in allow the last two.
    if parts[-1] not in ALLOWED_TLDS:
        return False
    if len(parts) >= 2 and parts[-2] in {"ac", "co", "edu", "gov", "ernet", "res", "nic"}:
        if parts[-1] not in {"in", "uk", "za", "nz", "au"} and parts[-1] != "in":
            # still ok if last is allowed; mainly gate nonsense like ion.this
            pass
    # Reject domains whose labels look like JS property chains
    junk_labels = {"this", "useragent", "prototype", "constructor", "undefined", "jquery"}
    if any(p in junk_labels for p in parts):
        return False
    return True


def decode_cfemail(encoded: str) -> Optional[str]:
    """Decode Cloudflare data-cfemail obfuscation used on many .edu sites."""
    try:
        raw = encoded.strip()
        if len(raw) < 4 or len(raw) % 2:
            return None
        key = int(raw[:2], 16)
        chars = [chr(int(raw[i : i + 2], 16) ^ key) for i in range(2, len(raw), 2)]
        return clean_email("".join(chars))
    except Exception:
        return None


def deobfuscate_email(raw: str | None) -> Optional[str]:
    """Convert display forms like user[at]nic[dot]in — from IASGovt email_utils."""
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
    return clean_email(match.group(1) if match.lastindex else match.group(0))


def is_ignored_email(email: str) -> bool:
    """Block technical / platform / CSS junk (same rules as NasscomScraper)."""
    email_lower = email.lower().strip()
    if email_lower.count("@") != 1:
        return True
    local, domain = email_lower.split("@", 1)

    if any(sub in email_lower for sub in IGNORE_SUBSTRINGS):
        return True
    if domain in FAKE_DOMAINS or any(domain.endswith("." + d) for d in FAKE_DOMAINS):
        return True
    if any(p.search(email_lower) for p in IGNORE_PATTERNS):
        return True
    if any(local.startswith(p) or local == p.rstrip("._-") for p in TECH_LOCAL_PREFIXES):
        return True
    if "wix" in local or "wordpress" in local or "wix" in domain or "wordpress" in domain:
        return True
    if local in NOISE_TECH_LOCALS:
        return True
    if re.search(
        r"(^|[._\-])(technical|techsupport|sysadmin|devops|webmaster)([._\-]|$)",
        local,
    ):
        return True
    return False


def _registrable_domain(host: str) -> str:
    """Best-effort registrable domain (handles .co.in / .ac.uk / .edu.in)."""
    host = host.lower().removeprefix("www.").strip(".")
    parts = [p for p in host.split(".") if p]
    if len(parts) < 2:
        return host
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "edu", "gov"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_college_domain(domain: str) -> bool:
    """Educational / college domains (.edu, .ac.*, .edu.*)."""
    parts = [p for p in domain.lower().strip(".").split(".") if p]
    if not parts:
        return False
    return "edu" in parts or "ac" in parts


def is_personal_allowed_domain(domain: str) -> bool:
    d = domain.lower()
    if d in ALLOWED_PERSONAL_DOMAINS:
        return True
    return any(d.endswith("." + p) for p in ALLOWED_PERSONAL_DOMAINS)


def email_matches_site_domain(email_domain: str, site_host: str | None) -> bool:
    """True when the email belongs to the college website being scraped."""
    if not site_host:
        return False
    site = site_host.lower().removeprefix("www.").strip(".")
    ed = email_domain.lower().strip(".")
    if not site or not ed or "." not in site or "." not in ed:
        return False
    return _registrable_domain(ed) == _registrable_domain(site)


def is_allowed_contact_email(email: str, site_host: str | None = None) -> bool:
    """Keep only college/edu, gmail/yahoo, or this college's own website domain."""
    email_lower = (email or "").lower().strip()
    if email_lower.count("@") != 1:
        return False
    if is_ignored_email(email_lower):
        return False
    _, domain = email_lower.split("@", 1)
    if is_college_domain(domain):
        return True
    if is_personal_allowed_domain(domain):
        return True
    if email_matches_site_domain(domain, site_host):
        return True
    return False


def clean_email(raw: str) -> Optional[str]:
    email = unescape(raw).strip().lower().rstrip(".,;:)>]}")
    email = email.replace("mailto:", "")
    if email.count("@") != 1:
        return None
    local, domain = email.split("@", 1)
    if not local or not domain or "." not in domain:
        return None
    if len(email) > 120 or ".." in email:
        return None
    if any(ch.isspace() for ch in email):
        return None
    if is_ignored_email(email):
        return None
    if domain in FAKE_DOMAINS or any(domain.endswith("." + d) for d in FAKE_DOMAINS):
        return None
    if not _tld_ok(domain):
        return None
    # Skip image/file-looking locals
    if local.endswith((".png", ".jpg", ".gif", ".css", ".js")):
        return None
    if local in JS_CSS_LOCALS:
        return None
    # Role mailboxes (info@, mail@, placement@, …) are filtered later via
    # is_likely_person_email when person_only=True — do not drop them here.
    # Skip pure numeric / garbage
    if re.fullmatch(r"[0-9._\-]+", local):
        return None
    # Local must start with a letter (filters many template artifacts)
    if not local[0].isalpha():
        return None
    return email


def is_likely_person_email(email: str) -> bool:
    local = email.split("@", 1)[0]
    domain = email.split("@", 1)[1]
    if local in GENERIC_LOCAL_PARTS or local in JS_CSS_LOCALS:
        return False
    # Institutional / widget-ish locals
    if local.startswith(("princi", "principal", "office", "college", "sscoet", "dept")):
        return False
    if domain in {"sapp.com", "wa.me"}:
        return False
    # name.surname / first.last / initials patterns are good signals
    if "." in local or "_" in local or "-" in local:
        return True
    # short alphabetic locals often personal (e.g. ravi, anand)
    if re.fullmatch(r"[a-z]{3,20}", local):
        return True
    # gmail/yahoo with longer name-like locals
    if domain in {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "ymail.com"}:
        if re.fullmatch(r"[a-z][a-z0-9]{4,40}", local):
            return True
    return False


def _nearby_name(text: str, email: str, window: int = 120) -> Optional[str]:
    idx = text.lower().find(email.lower())
    if idx < 0:
        return None
    start = max(0, idx - window)
    chunk = text[start:idx]
    # Look for "Dr. Name" / "Prof. Name" patterns near the email
    m = re.search(
        r"(?i)((?:dr|prof|professor|mr|mrs|ms|miss)\.?\s+[A-Z][A-Za-z.'\-]+(?:\s+[A-Z][A-Za-z.'\-]+){0,3})\s*$",
        chunk,
    )
    if m:
        return WS_RE.sub(" ", m.group(1)).strip()
    # Fallback: last capitalized words before email
    m2 = re.search(
        r"([A-Z][A-Za-z.'\-]+(?:\s+[A-Z][A-Za-z.'\-]+){1,3})\s*$",
        chunk,
    )
    if m2:
        name = WS_RE.sub(" ", m2.group(1)).strip()
        if name.lower() not in {"email", "mail", "contact", "phone", "mobile"}:
            return name
    return None


def extract_emails_from_html(
    html: str,
    source_url: str,
    *,
    page_kind: str = "unknown",
    person_only: bool = True,
) -> list[ExtractedEmail]:
    if not html:
        return []
    # Hard cap — pathological HTML can freeze a worker inside regex
    if len(html) > 150_000:
        html = html[:150_000]

    found: dict[str, ExtractedEmail] = {}

    # mailto hrefs (simple; avoid nested .*? over huge docs)
    for m in re.finditer(r'(?i)href=["\']mailto:([^"\'?\s]+)', html):
        email = deobfuscate_email(m.group(1)) or clean_email(m.group(1))
        if email and (not person_only or is_likely_person_email(email)):
            found.setdefault(
                email,
                ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
            )

    # Cloudflare email protection (tight pattern)
    for m in re.finditer(r'data-cfemail=["\']([0-9a-fA-F]{4,})["\']', html):
        email = decode_cfemail(m.group(1))
        if not email:
            continue
        if person_only and not is_likely_person_email(email):
            continue
        found.setdefault(
            email,
            ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
        )

    text = TAG_RE.sub(" ", html)
    text = unescape(text)
    text = WS_RE.sub(" ", text)
    if len(text) > 100_000:
        text = text[:100_000]

    # IASGovt-style: normalize [at]/[dot] forms across the page text, then re-scan
    deob_text = text
    for pattern, replacement in _OBFUSCATION_REPLACEMENTS:
        deob_text = pattern.sub(replacement, deob_text)

    for m in EMAIL_RE.finditer(deob_text):
        email = clean_email(m.group(1))
        if not email:
            continue
        if person_only and not is_likely_person_email(email):
            continue
        if email not in found:
            found[email] = ExtractedEmail(
                email=email,
                name=_nearby_name(text, email) or _nearby_name(deob_text, email),
                source_url=source_url,
                page_kind=page_kind,
            )
        elif not found[email].name:
            found[email].name = _nearby_name(text, email) or _nearby_name(deob_text, email)

    for m in OBFUSCATED_RE.finditer(text):
        # Multi-level hosts: user [at] college [dot] ac [dot] in
        host = m.group(2)
        for pattern, replacement in _OBFUSCATION_REPLACEMENTS:
            host = pattern.sub(replacement, host)
        host = re.sub(r"\s+", "", host)
        email = clean_email(f"{m.group(1)}@{host}")
        if not email:
            continue
        if person_only and not is_likely_person_email(email):
            continue
        found.setdefault(
            email,
            ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
        )

    return list(found.values())


def extract_links(html: str, base_url: str) -> PageLinks:
    out = PageLinks()
    seen: set[str] = set()
    if not html:
        return out
    if len(html) > 150_000:
        html = html[:150_000]
    for m in re.finditer(
        r'(?i)<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>',
        html,
    ):
        href = unescape(m.group(1).strip())
        text = ""
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        path_l = (parsed.path or "").lower()
        if any(path_l.endswith(ext) for ext in EXT_SKIP):
            continue
        # Normalize without query/fragment for de-dup
        clean = urlunparse((parsed.scheme, parsed.netloc.lower(), parsed.path or "/", "", "", ""))
        if clean in seen:
            continue
        seen.add(clean)
        if not same_registrable_host(base_url, clean):
            continue
        if is_faculty_candidate_url(clean, text) or FACULTY_LINK_TEXT.search(text):
            out.faculty_urls.append(clean)
        else:
            out.other_urls.append(clean)
    return out


def prioritize_urls(urls: list[str], limit: int) -> list[str]:
    def score(u: str) -> tuple[int, int]:
        kind = classify_page(u)
        kind_rank = {"faculty": 0, "department": 1, "contact": 2, "about": 3, "other": 4}.get(
            kind, 5
        )
        return (kind_rank, len(u))

    unique = list(dict.fromkeys(urls))
    unique.sort(key=score)
    return unique[:limit]
