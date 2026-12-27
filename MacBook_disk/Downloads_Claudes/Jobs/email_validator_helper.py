"""
Central Email Exclusion & Validation Helper
Provides robust validation for contact emails using python 'email_validator' library
plus a comprehensive blacklist of placeholder, dummy, technical, and template emails.
"""

import re
try:
    from email_validator import validate_email, EmailNotValidError
    HAS_EMAIL_VALIDATOR = True
except ImportError:
    HAS_EMAIL_VALIDATOR = False

IMAGE_AND_ASSET_EXTS = (
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.bmp', '.ico', '.tiff', '.tif',
    '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.pdf', '.zip', '.mp4', '.mp3'
)

TECHNICAL_PREFIXES = (
    'helpdesk', 'techsupport', 'sysadmin', 'service', 'servicedesk',
    'admin', 'administrator', 'webmaster', 'postmaster', 'hostmaster',
    'abuse', 'noc', 'root', 'security', 'privacy', 'compliance'
)

# Known dummy / template / placeholder domains
DUMMY_DOMAINS = {
    'domain.com', 'yourdomain.com', 'mydomain.com', 'example.com', 'example.org', 'example.net',
    'test.com', 'sample.com', 'company.com', 'mycompany.com', 'site.com', 'website.com',
    'email.com',  # placeholder "someone@email.com"
    'xxx.com',    # placeholder / redacted fake domain
    'wixpress.com', 'sentry.io', 'sentry.com', 'schema.org', 'w3.org', 'gravatar.com',
    'wordpress.org', 'bootstrap.com', 'fontawesome.com', 'jquery.com', 'localhost', 'test', 'invalid'
}

# Known dummy local parts (placeholder names)
DUMMY_LOCAL_PARTS = {
    'user', 'username', 'user.name', 'example', 'sample', 'test', 'testing', 'dummy',
    'yourname', 'name', 'fname.lname', 'first.last', 'john.doe', 'johndoe', 'jane.doe',
    'janedoe', 'email', 'youremail', 'mail', 'myname', 'fullname', 'firstname.lastname',
    'someone', 'your.email', 'your_name', 'name_here', 'mail_here'
}

DUMMY_REGEX_PATTERNS = [
    re.compile(r'^user\d*$', re.IGNORECASE),
    re.compile(r'^test\d*$', re.IGNORECASE),
    re.compile(r'^example\d*$', re.IGNORECASE),
    re.compile(r'^sample\d*$', re.IGNORECASE),
    re.compile(r'^dummy\d*$', re.IGNORECASE)
]

def normalize_scraped_email(email: str) -> str:
    """Strip URL-encoding / whitespace junk from HTML/href scrapes."""
    import urllib.parse

    if not email:
        return ""
    # Decode %20 etc., then drop leftover whitespace
    cleaned = urllib.parse.unquote(str(email)).strip().lower()
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned


def is_valid_contact_email(email: str) -> bool:
    """
    Validates email against RFC standards and filters out dummy/placeholder/technical emails.
    Returns True if email is a valid, real contact email; False otherwise.
    """
    if not email:
        return False

    email_clean = normalize_scraped_email(email)
    if not email_clean or "@" not in email_clean:
        return False

    # Malformed: still contains URL-encoding or illegal whitespace residue
    if "%" in email_clean or any(ch.isspace() for ch in email_clean):
        return False
    # Local/domain must be printable ASCII without control chars
    if not all(32 < ord(ch) < 127 for ch in email_clean):
        return False
        
    parts = email_clean.split('@')
    if len(parts) != 2:
        return False
        
    local_part, domain_part = parts[0].strip(), parts[1].strip()
    
    if not local_part or not domain_part:
        return False

    # Reject encoded-space leftovers that became empty-looking locals after bad decode
    if local_part.startswith((".", "-", "_")) or local_part.endswith((".", "-", "_")):
        return False

    # 1. Check with email_validator library if available
    if HAS_EMAIL_VALIDATOR:
        try:
            # check_deliverability=False avoids slow DNS queries during regex/scraping loops
            validate_email(email_clean, check_deliverability=False)
        except EmailNotValidError:
            return False

    # 2. Block image/asset extensions in domain
    if any(domain_part.endswith(ext) for ext in IMAGE_AND_ASSET_EXTS):
        return False

    # 3. Block technical / generic system prefixes
    if any(local_part == prefix or local_part.startswith(prefix + '.') or local_part.startswith(prefix + '_') for prefix in TECHNICAL_PREFIXES):
        return False

    # 4. Block known dummy / placeholder domains
    if domain_part in DUMMY_DOMAINS or any(domain_part.endswith('.' + d) for d in DUMMY_DOMAINS):
        return False
    if 'sentry' in domain_part or 'wixpress' in domain_part:
        return False

    # 5. Block known dummy local parts & patterns
    if local_part in DUMMY_LOCAL_PARTS:
        return False
    if any(pattern.match(local_part) for pattern in DUMMY_REGEX_PATTERNS):
        return False

    # 6. Block alphanumeric local parts > 30 chars (usually hash/session junk)
    if len(local_part) > 30 and local_part.isalnum():
        return False

    return True
