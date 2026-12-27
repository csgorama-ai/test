import re

# ==============================================================================
# EMAIL INTELLIGENCE ENGINE
# Centralized library for filtering false positives and dummy emails across the CRM
# ==============================================================================

# File extensions that often accidentally match Regex email patterns (e.g. artboard@2x.png)
INVALID_EXTENSIONS = (
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.mp4', '.pdf', '.css', 
    '.js', '.woff', '.woff2', '.ttf', '.eot', '.xml', '.json', '.bmp', '.ico', 
    '.exe', '.dll', '.zip', '.tar', '.gz'
)

# Substrings that strongly indicate a dummy, test, or template email
DUMMY_SUBSTRINGS = (
    'abc@abc', 'example', 'test.com', 'company.com', 'johndoe', 'janedoe', 
    'john.doe', 'jane.doe', 'domain.com', 'yourname', 'youremail', 'user@', 
    'email@', 'noreply@no', 'sentry', 'wixpress', '@email.com', '@xxx.com'
)

# Prefixes that indicate an auto-generated web asset or a template placeholder
DUMMY_PREFIXES = (
    'artboard', 'copy', 'icon', 'logo', 'image', 'img', 'asset', 'john@', 
    'jane@', 'you@', 'your@', 'name@', 'test@'
)

def is_valid_real_email(email: str) -> bool:
    """
    Pass an email string through the CRM Intelligence Filter.
    Returns True if the email is a genuine corporate contact, False if it is a dummy/asset.
    """
    if not email or not isinstance(email, str):
        return False

    import urllib.parse
    e = urllib.parse.unquote(email).strip().lower()
    e = re.sub(r"\s+", "", e)

    # Malformed if encoding residue remains after decode
    if "%" in e:
        return False
    
    # 1. Reject single-character prefixes (e.g. a@domain.com)
    if "@" not in e or len(e.split("@")[0]) <= 1:
        return False
        
    # 2. Reject web assets masquerading as emails
    if e.endswith(INVALID_EXTENSIONS):
        return False
        
    # 3. Reject known dummy prefixes
    if e.startswith(DUMMY_PREFIXES):
        return False
        
    # 4. Reject templates and placeholder substrings
    if any(bad in e for bad in DUMMY_SUBSTRINGS):
        return False

    # 4b. Reject placeholder domains
    domain = e.split("@", 1)[1]
    if domain in {"email.com", "example.com", "domain.com", "test.com", "company.com", "xxx.com"}:
        return False
        
    # 5. Must have a valid dot in the domain part
    parts = e.split('@')
    if len(parts) == 2 and '.' not in parts[1]:
        return False

    return True
