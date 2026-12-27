"""URL helpers and email extraction from HTML (company sites)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from typing import Optional
from urllib.parse import urljoin, urlparse, urlunparse

EMAIL_RE = re.compile(
    r"(?i)(?:mailto:)?([a-z0-9][a-z0-9._%+\-]*@[a-z0-9][a-z0-9.\-]*\.[a-z]{2,})",
)

OBFUSCATED_RE = re.compile(
    r"(?i)\b([a-z0-9][a-z0-9._%+\-]{0,64})\s*(?:\[?\s*at\s*\]?|\(at\)|@)\s*"
    r"([a-z0-9][a-z0-9.\-]{1,80})\s*(?:\[?\s*dot\s*\]?|\(dot\)|\.)\s*"
    r"([a-z]{2,})\b",
)

_OBFUSCATION_REPLACEMENTS = (
    (re.compile(r"\[dot\]", re.I), "."),
    (re.compile(r"\[at\]", re.I), "@"),
    (re.compile(r"\s+dot\s+", re.I), "."),
    (re.compile(r"\s+at\s+", re.I), "@"),
    (re.compile(r"\s*\(\s*dot\s*\)\s*", re.I), "."),
    (re.compile(r"\s*\(\s*at\s*\)\s*", re.I), "@"),
)

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

CONTACT_PATH_HINTS = (
    "contact",
    "about",
    "team",
    "people",
    "staff",
    "leadership",
    "management",
    "careers",
    "career",
    "jobs",
    "join-us",
    "joinus",
    "partners",
    "partnerships",
    "partner",
    "media",
    "press",
    "newsroom",
    "support",
    "help",
    "privacy",
    "legal",
    "terms",
    "investors",
    "investor",
    "reach-us",
    "get-in-touch",
    "enquiry",
    "inquiry",
    "connect",
)

CONTACT_LINK_TEXT = re.compile(
    r"(?i)\b("
    r"contact|about|team|people|staff|leadership|management|"
    r"careers?|jobs?|join\s*us|partners?|partnerships?|"
    r"media|press|newsroom|support|help|privacy|legal|terms|"
    r"investors?|reach\s*us|get\s*in\s*touch|enquiry|inquiry"
    r")\b"
)

# Lower score = crawled sooner. Matches the user's priority list.
PATH_PRIORITY = (
    ("contact", 0),
    ("contact-us", 0),
    ("contactus", 0),
    ("get-in-touch", 0),
    ("reach-us", 0),
    ("enquiry", 1),
    ("inquiry", 1),
    ("about-us", 2),
    ("aboutus", 2),
    ("about", 2),
    ("careers", 3),
    ("career", 3),
    ("jobs", 3),
    ("join-us", 3),
    ("joinus", 3),
    ("team", 4),
    ("our-team", 4),
    ("leadership", 4),
    ("management", 4),
    ("people", 4),
    ("partners", 5),
    ("partnerships", 5),
    ("partner", 5),
    ("media", 6),
    ("press", 6),
    ("newsroom", 6),
    ("support", 7),
    ("help", 7),
    ("privacy", 8),
    ("privacy-policy", 8),
    ("legal", 8),
    ("terms", 8),
    ("investors", 9),
    ("investor", 9),
)

# Keep business mailboxes; only drop true noise roles / platform junk.
NOISE_LOCAL_PARTS = frozenset(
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
        # Technical / infra roles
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
        "server",
        "servers",
        "cdn",
        "api",
        "noreply-technical",
    }
)

# Copied/adapted from CRM\Colleges campaign ignore + Wix/WordPress junk from scrape logs.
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
    "nodal",
    "appellate",
    "media",
    "helpdesk",
    "e-container",
    "e-containers",
    "single-post",
    "hotjar",
    "ic-render",
)

IGNORE_EXACT_DOMAINS = frozenset(
    {
        "ic.com",
        "your-domain.com",
        "yourdomain.com",
        "test.com",
        "example.com",
        "example.org",
        "mysite.com",
        "parastorage.com",
        "wixpress.com",
        "sentry-next.wixpress.com",
        "domain.com",
        "email.com",
        "placeholder.com",
        "countries.com",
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
        "whatsapp.com",
        "wa.me",
        "sentry.io",
        "squarespace.com",
        "cloudflare.com",
        "rediffmail.com",
        "company.com",
        "company.org",
        "company.net",
        "ions.com",
        "ion.com",
        "acme.com",
        "emailprovider.com",
        "domain.tld",
        # CSS / theme false-positive domains from scrape logs
        "e-container.site",
        "e-containers.site",
        "single-post.site",
        "e.single-post.site",
        "hotjar.com",
        "ic.hotjar.com",
        "ic-render.de",
    }
)

FAKE_DOMAINS = IGNORE_EXACT_DOMAINS

IGNORE_PATTERNS = (
    re.compile(r"^[a-f0-9]{24,}@", re.I),  # long hex hashes (Gravatar/plugins)
    re.compile(r"your-?domain", re.I),
    re.compile(r"your-?site", re.I),
    re.compile(r"your-?email", re.I),
    re.compile(r"example\.", re.I),
    re.compile(r"wixst@", re.I),
    re.compile(r"@ic\.parastorage\.", re.I),
    re.compile(r"^(static|music|video|staticorigin|locale)[._\-]", re.I),
    re.compile(r"^(you|me|your|name|email|username|user|someone|anybody)@", re.I),
    re.compile(r"@company\.(com|org|net)$", re.I),
    re.compile(r"@ions?\.com$", re.I),
    # Theme/CSS junk: ast-separ@e-container.site, *.single-post.site, etc.
    re.compile(r"@e-containers?\.site$", re.I),
    re.compile(r"@(?:[\w-]+\.)?single-post\.site$", re.I),
    re.compile(r"@[\w.-]*container[\w.-]*\.site$", re.I),
    re.compile(r"(?:^|[._\-])separ@", re.I),
    re.compile(r"^full-width-content\.", re.I),
)

# Technical local-part tokens (Wix CDN / platform noise)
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

# Personal inboxes allowed alongside college / company domains.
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
        "online",
        "site",
        "website",
        "live",
        "mail",
        "email",
        "cloud",
        "tech",
        "app",
        "dev",
        "software",
        "solutions",
        "company",
        "global",
        "asia",
        "name",
        "pro",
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
    source_url: str = ""
    page_kind: str = "unknown"


@dataclass
class PageLinks:
    contact_urls: list[str] = field(default_factory=list)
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
    return urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", "", "", "")
    )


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
    if "contact" in blob or "reach" in blob or "get-in-touch" in blob or "enquiry" in blob or "inquiry" in blob:
        return "contact"
    if "about" in blob:
        return "about"
    if any(h in blob for h in ("career", "job", "join-us", "joinus")):
        return "careers"
    if any(h in blob for h in ("team", "people", "staff", "leadership", "management")):
        return "team"
    if "partner" in blob:
        return "partners"
    if any(h in blob for h in ("media", "press", "newsroom")):
        return "media"
    if "support" in blob or "help" in blob:
        return "support"
    if any(h in blob for h in ("privacy", "legal", "terms")):
        return "legal"
    if "investor" in blob:
        return "investors"
    return "other"


def path_priority_score(url: str, link_text: str = "") -> int:
    """Numeric crawl priority; lower is better. Exact path hints beat kind buckets."""
    path = urlparse(url).path.lower().strip("/")
    blob = f"{path} {link_text}".lower()
    for hint, rank in PATH_PRIORITY:
        if hint in path.split("/") or f"/{hint}" in f"/{path}/" or hint in blob:
            # Prefer exact last path segment matches
            segments = [s for s in path.split("/") if s]
            if segments and segments[-1] == hint:
                return rank
            if hint in path:
                return rank + 1
    kind = classify_page(url, link_text)
    return {
        "contact": 0,
        "about": 2,
        "careers": 3,
        "team": 4,
        "partners": 5,
        "media": 6,
        "support": 7,
        "legal": 8,
        "investors": 9,
        "other": 20,
    }.get(kind, 20)


def is_contact_candidate_url(url: str, link_text: str = "") -> bool:
    kind = classify_page(url, link_text)
    if kind != "other":
        return True
    blob = f"{url} {link_text}".lower()
    return any(h in blob for h in CONTACT_PATH_HINTS)


def _tld_ok(domain: str) -> bool:
    parts = [p for p in domain.split(".") if p]
    if len(parts) < 2:
        return False
    for p in parts:
        if not re.fullmatch(r"[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?", p):
            return False
    if parts[-1] not in ALLOWED_TLDS:
        return False
    junk_labels = {"this", "useragent", "prototype", "constructor", "undefined", "jquery"}
    if any(p in junk_labels for p in parts):
        return False
    return True


def decode_cfemail(encoded: str) -> Optional[str]:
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
    """CRM\Colleges-style ignore list + Wix/WordPress/technical junk."""
    email_lower = email.lower().strip()
    if email_lower.count("@") != 1:
        return True
    local, domain = email_lower.split("@", 1)

    if any(sub in email_lower for sub in IGNORE_SUBSTRINGS):
        return True
    if domain in IGNORE_EXACT_DOMAINS or any(
        domain.endswith("." + d) for d in IGNORE_EXACT_DOMAINS
    ):
        return True
    if any(p.search(email_lower) for p in IGNORE_PATTERNS):
        return True
    if any(local.startswith(p) or local == p.rstrip("._-") for p in TECH_LOCAL_PREFIXES):
        return True
    if "wix" in local or "wordpress" in local or "wix" in domain or "wordpress" in domain:
        return True
    # Block technical local-parts even when not caught by substring list.
    if local in NOISE_LOCAL_PARTS:
        return True
    if re.search(r"(^|[._\-])(technical|techsupport|sysadmin|devops|webmaster)([._\-]|$)", local):
        return True
    return False


def _registrable_domain(host: str) -> str:
    """Best-effort registrable domain (handles .co.in / .ac.uk / .edu.in)."""
    host = host.lower().removeprefix("www.").strip(".")
    parts = [p for p in host.split(".") if p]
    if len(parts) < 2:
        return host
    # second-level public suffixes common in this scrape set
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "edu", "gov"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_college_domain(domain: str) -> bool:
    """Educational / college domains (.edu, .ac.*, .edu.*)."""
    parts = [p for p in domain.lower().strip(".").split(".") if p]
    if not parts:
        return False
    # edu / ac as any label: uni.edu, iit.ac.in, college.edu.in, ox.ac.uk
    return "edu" in parts or "ac" in parts


def is_personal_allowed_domain(domain: str) -> bool:
    d = domain.lower()
    if d in ALLOWED_PERSONAL_DOMAINS:
        return True
    return any(d.endswith("." + p) for p in ALLOWED_PERSONAL_DOMAINS)


def email_matches_site_domain(email_domain: str, site_host: str | None) -> bool:
    """True when the email belongs to the company website being scraped."""
    if not site_host:
        return False
    site = site_host.lower().removeprefix("www.").strip(".")
    ed = email_domain.lower().strip(".")
    if not site or not ed or "." not in site or "." not in ed:
        return False
    return _registrable_domain(ed) == _registrable_domain(site)


def is_allowed_contact_email(email: str, site_host: str | None = None) -> bool:
    """Keep only college, gmail/yahoo, or the scraped company's own domain.

    Everything else (third-party junk like e-container.site, analytics,
    unrelated businesses) is blocked.
    """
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
    if local.endswith((".png", ".jpg", ".gif", ".css", ".js")):
        return None
    if local in JS_CSS_LOCALS or local in NOISE_LOCAL_PARTS:
        return None
    if re.fullmatch(r"[0-9._\-]+", local):
        return None
    if not local[0].isalnum():
        return None
    return email


def _nearby_name(text: str, email: str, window: int = 120) -> Optional[str]:
    idx = text.lower().find(email.lower())
    if idx < 0:
        return None
    start = max(0, idx - window)
    chunk = text[start:idx]
    m = re.search(
        r"([A-Z][A-Za-z.'\-]+(?:\s+[A-Z][A-Za-z.'\-]+){1,3})\s*$",
        chunk,
    )
    if m:
        name = WS_RE.sub(" ", m.group(1)).strip()
        if name.lower() not in {"email", "mail", "contact", "phone", "mobile"}:
            return name
    return None


def extract_emails_from_html(
    html: str,
    source_url: str,
    *,
    page_kind: str = "unknown",
) -> list[ExtractedEmail]:
    if not html:
        return []

    found: dict[str, ExtractedEmail] = {}

    for m in re.finditer(
        r'(?is)<a\s[^>]*href=["\']mailto:([^"\'?\s]+)["\'][^>]*>(.*?)</a>',
        html,
    ):
        email = deobfuscate_email(m.group(1)) or clean_email(m.group(1))
        if not email:
            continue
        link_text = WS_RE.sub(" ", TAG_RE.sub(" ", unescape(m.group(2)))).strip()
        name = None
        if link_text and "@" not in link_text and len(link_text) < 80:
            if re.search(r"[A-Za-z]{2,}", link_text):
                name = link_text
        found[email] = ExtractedEmail(
            email=email, name=name, source_url=source_url, page_kind=page_kind
        )

    for m in re.finditer(r'(?i)href=["\']mailto:([^"\'?\s]+)', html):
        email = deobfuscate_email(m.group(1)) or clean_email(m.group(1))
        if email:
            found.setdefault(
                email,
                ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
            )

    for m in re.finditer(r'data-cfemail=["\']([0-9a-fA-F]+)["\']', html):
        email = decode_cfemail(m.group(1))
        if email:
            found.setdefault(
                email,
                ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
            )

    text = TAG_RE.sub(" ", html)
    text = unescape(text)
    text = WS_RE.sub(" ", text)

    deob_text = text
    for pattern, replacement in _OBFUSCATION_REPLACEMENTS:
        deob_text = pattern.sub(replacement, deob_text)

    for m in EMAIL_RE.finditer(deob_text):
        email = clean_email(m.group(1))
        if not email:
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
        email = clean_email(f"{m.group(1)}@{m.group(2)}.{m.group(3)}")
        if email:
            found.setdefault(
                email,
                ExtractedEmail(email=email, source_url=source_url, page_kind=page_kind),
            )

    return list(found.values())


def extract_links(html: str, base_url: str) -> PageLinks:
    out = PageLinks()
    seen: set[str] = set()
    for m in re.finditer(
        r'(?is)<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        html,
    ):
        href = unescape(m.group(1).strip())
        text = WS_RE.sub(" ", TAG_RE.sub(" ", m.group(2))).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        path_l = (parsed.path or "").lower()
        if any(path_l.endswith(ext) for ext in EXT_SKIP):
            continue
        clean = urlunparse(
            (parsed.scheme, parsed.netloc.lower(), parsed.path or "/", "", "", "")
        )
        if clean in seen:
            continue
        seen.add(clean)
        if not same_registrable_host(base_url, clean):
            continue
        if is_contact_candidate_url(clean, text) or CONTACT_LINK_TEXT.search(text):
            out.contact_urls.append(clean)
        else:
            out.other_urls.append(clean)
    return out


def prioritize_urls(urls: list[str], limit: int) -> list[str]:
    def score(u: str) -> tuple[int, int, int]:
        return (path_priority_score(u), len(urlparse(u).path), len(u))

    unique = list(dict.fromkeys(urls))
    unique.sort(key=score)
    return unique[:limit]
