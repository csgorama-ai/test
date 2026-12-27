"""
Heuristics to spot technical / system / placeholder emails before sending.

Hard blocks are enforced by clean_email(). Audit mode also flags "suspect"
addresses that currently pass filters but look machine-generated — review those
and add new tokens to blocked_domains.txt when confirmed.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
BLOCKLIST_FILE = PROJECT_DIR / "blocked_domains.txt"

# Built-in domain tokens (substring match on domain).
BUILTIN_BLOCKED_DOMAIN_SUBSTRINGS = (
    "wix", "wixpress", "wixsite", "sentry", "amazonaws", "cloudfront",
    "mailchimp", "sendgrid", "mandrill", "postmarkapp", "mailgun",
    "example.com", "example.org", "example.net", "test.com", "email.com",
    "domain.com", "company.com", "yourdomain", "sentry.io",
    "zendesk", "freshdesk", "intercom", "hubspotemail", "hs-mailbox",
    "squarespace", "weebly", "shopifyemail", "githubusercontent",
    "noreply", "donotreply", "bounce.", "bounces.",
)

PLACEHOLDER_LOCALS = {
    "name", "firstname", "lastname", "email", "yourname", "username",
    "you", "user", "your", "your-email", "test", "abc", "xyz", "me", "admin",
}

SKIP_LOCAL_PARTS = (
    "noreply", "no-reply", "donotreply", "abuse", "postmaster", "webmaster",
    "hostmaster", "mailer-daemon", "bounce", "privacy", "unsubscribe",
)


def load_extra_blocked_domains(path: Path | None = None) -> tuple[str, ...]:
    """Load extra domain substrings from blocked_domains.txt (one per line)."""
    file_path = Path(path or BLOCKLIST_FILE)
    extra: list[str] = []
    if not file_path.exists():
        return tuple()
    for line in file_path.read_text(encoding="utf-8").splitlines():
        line = line.strip().lower()
        if not line or line.startswith("#"):
            continue
        extra.append(line)
    return tuple(extra)


def domain_hits_blocked_token(domain: str, token: str) -> bool:
    """True if domain matches a block token without false hits like mail.com ⊂ gmail.com."""
    d = (domain or "").lower().strip().strip(".")
    t = (token or "").lower().strip().strip(".")
    if not d or not t:
        return False
    if "." in t:
        return d == t or d.endswith("." + t) or (f".{t}." in f".{d}.")
    # Single-label tokens (wix, sentry): match whole label or label containing token.
    # Require token length >= 3 and avoid matching inside longer unrelated labels
    # only when token is a clear prefix/suffix/equality of the label.
    for label in d.split("."):
        if label == t or label.startswith(t) or label.endswith(t):
            return True
    return False


def all_blocked_domain_substrings() -> tuple[str, ...]:
    return tuple(dict.fromkeys(BUILTIN_BLOCKED_DOMAIN_SUBSTRINGS + load_extra_blocked_domains()))


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = Counter(s)
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _vowel_ratio(s: str) -> float:
    letters = [c for c in s.lower() if c.isalpha()]
    if not letters:
        return 0.0
    vowels = sum(1 for c in letters if c in "aeiou")
    return vowels / len(letters)


def normalize_raw_email(raw_email: str) -> str:
    if not raw_email:
        return ""
    import urllib.parse
    unquoted = str(raw_email).strip()
    for _ in range(3):
        decoded = urllib.parse.unquote(unquoted)
        if decoded == unquoted:
            break
        unquoted = decoded
    unquoted = unquoted.strip().lower()
    unquoted = re.sub(r"^(?:u003[ce]|3[ce]|%3[ce])+", "", unquoted)
    if unquoted in {"none_found", "none", "n/a", "na", "null", "nil"}:
        return ""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", unquoted)
    return match.group(0) if match else ""


def classify_email(raw_email: str) -> dict:
    """
    Return classification for an email.

    status: 'invalid' | 'blocked' | 'suspect' | 'ok'
    reasons: human-readable why blocked/suspect
    """
    email = normalize_raw_email(raw_email)
    if not email:
        return {"email": "", "status": "invalid", "reasons": ["no_valid_email"], "local": "", "domain": ""}

    local, _, domain = email.partition("@")
    reasons: list[str] = []
    blocked_tokens = all_blocked_domain_substrings()

    for token in blocked_tokens:
        if domain_hits_blocked_token(domain, token):
            reasons.append(f"blocked_domain:{token}")

    if local in PLACEHOLDER_LOCALS:
        reasons.append("placeholder_local")
    if re.fullmatch(r"[0-9a-f]{20,}", local):
        reasons.append("hex_hash_local")
    if re.fullmatch(r"[0-9a-f-]{32,}", local.replace(".", "")):
        reasons.append("uuid_like_local")
    for kw in SKIP_LOCAL_PARTS:
        if kw in local:
            reasons.append(f"skip_local:{kw}")
            break
    if len(email) > 80 or len(local) > 60:
        reasons.append("too_long")

    hard = [r for r in reasons if r.startswith("blocked_domain:") or r in {
        "placeholder_local", "hex_hash_local", "uuid_like_local", "too_long",
    } or r.startswith("skip_local:")]
    if hard:
        return {"email": email, "status": "blocked", "reasons": reasons, "local": local, "domain": domain}

    # Soft suspects (pass today, but often technical)
    suspect: list[str] = []
    entropy = _shannon_entropy(re.sub(r"[^a-z0-9]", "", local))
    vowels = _vowel_ratio(local)
    alnum = re.sub(r"[^a-z0-9]", "", local)

    if len(alnum) >= 16 and entropy >= 3.5 and vowels < 0.22:
        suspect.append(f"high_entropy_local(entropy={entropy:.2f},vowels={vowels:.2f})")
    if len(alnum) >= 24 and vowels < 0.18:
        suspect.append("long_low_vowel_local")
    if re.fullmatch(r"[0-9]+", local):
        suspect.append("numeric_local")
    if re.search(r"(^|\.)(cdn|static|assets|tracking|pixel|mailer|esp)(\.|$)", domain):
        suspect.append("tech_looking_domain")
    if domain.endswith(".io") and re.fullmatch(r"[0-9a-f]{12,}", local[:32] if len(local) >= 12 else ""):
        suspect.append("io_hash_local")
    if local.count(".") >= 3 or local.count("-") >= 3:
        suspect.append("segmented_local")

    if suspect:
        return {"email": email, "status": "suspect", "reasons": suspect, "local": local, "domain": domain}

    return {"email": email, "status": "ok", "reasons": [], "local": local, "domain": domain}


def is_sendable(raw_email: str, allow_role_addresses: bool = False) -> str:
    """Return cleaned email if sendable, else ''."""
    result = classify_email(raw_email)
    if result["status"] != "ok" and result["status"] != "suspect":
        return ""
    # Role-address filtering kept in send_emails.clean_email for send path.
    # For hard quality gate: blocked/invalid never send; suspect still sendable
    # unless caller chooses to exclude.
    if result["status"] == "blocked" or result["status"] == "invalid":
        return ""
    email = result["email"]
    if not allow_role_addresses:
        # Reuse role keywords from send path lightly
        local = result["local"]
        role_kw = (
            "privacy", "noreply", "support", "sales", "admin", "helpdesk",
            "webmaster", "postmaster", "billing", "unsubscribe",
        )
        for kw in role_kw:
            if (
                local == kw
                or local.startswith(kw + ".")
                or local.startswith(kw + "_")
                or local.endswith("." + kw)
                or local.endswith("_" + kw)
            ):
                return ""
    return email
