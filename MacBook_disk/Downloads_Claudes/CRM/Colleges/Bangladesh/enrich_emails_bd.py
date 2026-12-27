import sqlite3
import time
import random
import logging
import urllib.request
import urllib.error
import urllib.parse
import concurrent.futures
import ssl
import re
import os
import argparse

# Setup logging
logger = logging.getLogger(__name__)

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/bangladesh/colleges_bangladesh.db"

# ── Email regex ────────────────────────────────────────────────────────────────
EMAIL_REGEX = r'[a-zA-Z0-9_.+-]{1,64}@[a-zA-Z0-9-]{1,255}\.[a-zA-Z]{2,10}'

# ── False-positive filters ─────────────────────────────────────────────────────
# Substrings that indicate a match is NOT a real email
BAD_SUBSTRINGS = [
    'example', 'yourname', 'youremail', 'user@', 'email@',
    '@2x.', '@3x.', 'abc@abc', 'artboard', 'copy-', 'icon-', 'logo-', 'image-', 'asset-',
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.mp4', '.pdf', '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.xml', '.json', '.bmp', '.ico', '.exe', '.dll', '.zip', '.tar', '.gz',
    'sentry', 'wixpress', 'domain.com', 'test@', 'noreply@no', 'john@', 'jane@', 'johndoe', 'janedoe', 'john.doe', 'jane.doe', 'you@', 'your@', 'name@', 'company.com']

# If the LOCAL PART (before @) looks like a version number or library name, skip it
VERSION_LIKE = re.compile(r'^\d+\.\d+')        # e.g. 5.0.0, 2.3
LIBRARY_NAMES = re.compile(
    r'^(bootstrap|ionicons|jquery|popper|fontawesome|swiper|glide|aos|animate|'
    r'slick|owl|wow|magnific|select2|chosen|datepicker|moment|lodash|axios|'
    r'vue|react|angular|ember|backbone|knockout|require|define|module|exports|'
    r'webpack|rollup|parcel|gulp|grunt|sass|less|postcss|autoprefixer|'
    r'normalize|reset|tailwind|bulma|foundation|materialize|semantic|uikit|'
    r'chart|d3|echarts|highcharts|plotly|leaflet|mapbox|openlayers)$',
    re.IGNORECASE
)


def is_real_email(email: str) -> bool:
    import sys
    scripts = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "python_scripts"))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from email_intelligence import is_valid_real_email

    if not is_valid_real_email(email):
        return False

    """Return True only if the email looks like a genuine address."""
    e = email.lower()

    # Must have a dot in the domain part
    parts = e.split('@')
    if len(parts) != 2:
        return False
    local, domain = parts
    if '.' not in domain:
        return False

    # Block bad substrings
    if any(bad in e for bad in BAD_SUBSTRINGS):
        return False

    # Block version-number locals  (e.g. 5.0.0-beta2@…)
    if VERSION_LIKE.match(local):
        return False

    # Block known library names as locals
    if LIBRARY_NAMES.match(local):
        return False

    # Block single-character locals (too generic)
    if len(local) < 3:
        return False

    # Domain TLD sanity check – must end in a known-ish TLD
    tld = domain.rsplit('.', 1)[-1]
    if len(tld) < 2 or tld.isdigit():
        return False

    return True


def extract_email_from_html(html_content: str) -> str:
    """Extract the best real email address from raw HTML."""

    # De-obfuscate hidden emails
    import re as _re
    html_content = _re.sub(r'\s*\[\s*at\s*\]\s*', '@', html_content, flags=_re.IGNORECASE)
    html_content = _re.sub(r'\s*\(\s*at\s*\)\s*', '@', html_content, flags=_re.IGNORECASE)
    html_content = _re.sub(r'\s*\[\s*dot\s*\]\s*', '.', html_content, flags=_re.IGNORECASE)
    html_content = _re.sub(r'\s*\(\s*dot\s*\)\s*', '.', html_content, flags=_re.IGNORECASE)
    raw_matches = re.findall(EMAIL_REGEX, html_content)
    valid = [e.lower() for e in raw_matches if is_real_email(e)]

    if not valid:
        return ""

    # Prefer the most-frequent email (often the official one repeated in footer)
    return max(set(valid), key=valid.count)


# ── URL helpers ────────────────────────────────────────────────────────────────
INVALID_DOMAINS = [
    'ilmkidunya.com', 'hamariweb.com', 'scribd.com', 'yandex.com',
    'facebook.com', 'instagram.com', 'linkedin.com', 'justdial.com',
    'shiksha.com', 'sohopathi.com', 'collegedunia.com', 'ugc-universities.gov.bd',
    'wikipedia.org', 'youtube.com', 'twitter.com',
]

# Sub-pages to try in order after the homepage
CONTACT_PATHS = ['/contact', '/contact-us', '/contacts', '/about', '/about-us', '/administration']


def get_root_url(website: str) -> str:
    """Strip query strings and deep paths; return the root URL."""
    if not website.startswith('http'):
        website = 'https://' + website
    parsed = urllib.parse.urlparse(website)
    # Keep only scheme + netloc (e.g. https://du.ac.bd)
    return f"{parsed.scheme}://{parsed.netloc}"


def fetch_url(url: str, ctx, timeout: int = 15) -> str:
    """Fetch a single URL and return HTML text, or '' on failure."""
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/124.0.0.0 Safari/537.36'
            ),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        }
    )
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(urllib.request.urlopen, req, None, timeout, ctx)
            try:
                response = future.result(timeout=timeout + 3)
            except concurrent.futures.TimeoutError:
                raise Exception(f"Timed out fetching {url}")
        with response:
            return response.read().decode('utf-8', errors='ignore')
    except Exception as e:
        logger.debug(f"  fetch failed [{url}]: {e}")
        return ''


def fetch_email_for_college(raw_website: str) -> str:
    """
    Try the root URL, then common contact/about sub-pages.
    Return the first real email found, or ''.
    """
    # Skip known directory / social sites
    for inv in INVALID_DOMAINS:
        if inv in raw_website.lower():
            logger.info(f"  Skipping directory/social site: {raw_website}")
            return ""

    root = get_root_url(raw_website)
    ctx  = ssl._create_unverified_context()

    urls_to_try = [root] + [root.rstrip('/') + path for path in CONTACT_PATHS]

    for url in urls_to_try:
        logger.debug(f"  Trying: {url}")
        html = fetch_url(url, ctx)
        if not html:
            continue
        email = extract_email_from_html(html)
        if email:
            logger.info(f"  Found on [{url}]: {email}")
            return email

    return ""


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Enrich college database with emails from websites")
    parser.add_argument("--limit", type=int, default=0,
                        help="Max colleges to process (0 = all pending)")
    parser.add_argument("--workers", type=int, default=15, help="Parallel college workers")
    args = parser.parse_args()
    workers = max(1, int(args.workers))

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # ── Fix previously saved fake emails ──────────────────────────────────────
    logger.info("Checking for previously saved fake emails...")
    cursor.execute(
        "SELECT id, name, email FROM colleges_bangladesh WHERE email != '' AND email IS NOT NULL AND email != 'NONE_FOUND'"
    )
    all_saved = cursor.fetchall()
    fixed = 0
    for row in all_saved:
        if not is_real_email(row['email']):
            logger.info(f"  Resetting fake email '{row['email']}' for: {row['name']}")
            cursor.execute("UPDATE colleges_bangladesh SET email = '' WHERE id = ?", (row['id'],))
            fixed += 1
    if fixed:
        conn.commit()
        logger.info(f"Reset {fixed} fake emails back to empty — they will be re-processed.")

    # ── Fetch pending colleges ─────────────────────────────────────────────────
    query = (
        "SELECT id, name, website FROM colleges_bangladesh "
        "WHERE website != '' AND website IS NOT NULL "
        "AND (email = '' OR email IS NULL)"
    )
    if args.limit > 0:
        query += f" LIMIT {args.limit}"

    cursor.execute(query)
    colleges = [(r["id"], r["name"], r["website"]) for r in cursor.fetchall()]
    conn.close()
    total = len(colleges)

    import sys
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed

    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "python_scripts")))
    from console_progress import ConsoleProgress, ConsoleProgressLogHandler

    progress = ConsoleProgress(total, label="Bangladesh Colleges")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(ConsoleProgressLogHandler(progress))

    logger.info(f"Found {total} colleges | workers={workers}")
    if total == 0:
        return

    db_lock = threading.Lock()
    write_conn = sqlite3.connect(DB_PATH, timeout=60.0, check_same_thread=False)
    updated_count = 0

    def one(item):
        college_id, name, website = item
        logger.info(f"{name} -> {website}")
        email = fetch_email_for_college(website)
        with db_lock:
            if email:
                write_conn.execute(
                    "UPDATE colleges_bangladesh SET email = ? WHERE id = ?",
                    (email, college_id),
                )
            else:
                write_conn.execute(
                    "UPDATE colleges_bangladesh SET email = 'NONE_FOUND' WHERE id = ?",
                    (college_id,),
                )
            write_conn.commit()
        if email:
            logger.info(f"  ✔ Saved: {email}")
            return 1
        logger.info("  ✘ No email found. Marking NONE_FOUND.")
        return 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(one, item) for item in colleges]
        for fut in as_completed(futs):
            try:
                updated_count += int(fut.result() or 0)
            except Exception as e:
                logger.error("Worker failed: %s", e)
            progress.record_done()

    write_conn.close()
    logger.info(f"Done! Found emails for {updated_count} out of {total} processed.")


if __name__ == '__main__':
    main()
