"""Collect official emails and mobiles from department websites listed by iGOT.

Seeds come from the starter list (ministries and state education / skill sites)
and from iGOT search (https://igod.gov.in/). Each site's contact, directory and
who's-who pages are opened. A row is kept only when it has an email or a mobile.
Landlines alone are not stored.

    python3 scrape_igod_emails.py
    python3 scrape_igod_emails.py --limit 20
    python3 scrape_igod_emails.py --status
    python3 scrape_igod_emails.py --export data/igod_contacts.csv
"""

from __future__ import annotations

import argparse
import csv
import logging
import re
import sqlite3
import sys
import time
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor

import httpx

import project_paths  # noqa: F401
from project_paths import DATA_DIR, LOGS_DIR

STARTER_LIST = Path("/Users/sandeepjain/Downloads/indian_government_ministries_and_departments.txt")
EXPANDED_LIST = Path("/Users/sandeepjain/Downloads/expanded_indian_government_website_seed_list.txt")
SKIP_HOSTS = {"igod.gov.in", "india.gov.in", "www.india.gov.in"}
STATE_HEADING = re.compile(
    r"department|directorate|commissionerate|scheme|programme|mission|academ",
    re.I,
)
STATE_KEEP = re.compile(
    r"education|school|\bhigher\b|technical|scert|skill|vocational|"
    r"employment|labour|labor|apprentice|personnel|general administration|"
    r"\bindustr|msme|startup|entrepreneur|information technology|"
    r"e-?\s?governance|\byouth\b|sports|social welfare|social justice|"
    r"women and child|tribal|rural development|science and technology",
    re.I,
)
IGOD = "https://igod.gov.in"
UNION_LISTINGS = (
    f"{IGOD}/ug/E002/organizations",
    f"{IGOD}/ug/E003/organizations",
)
DB_PATH = DATA_DIR / "igod_contacts.db"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
IGOD_SEARCHES = (
    "Education Department",
    "School Education",
    "Higher Education",
    "Skill Development",
    "Technical Education",
    "Employment Department",
)
CONTACT_PATHS = (
    "/contact", "/contact-us", "/contactus", "/contact-us.php",
    "/whos-who", "/who-is-who", "/directory", "/telephone-directory",
    "/about-us", "/rti", "/en/contact-us",
)
CONTACT_HINT = re.compile(
    r"contact|who.?s.?who|directory|officer|telephone|phone|about-us|nodal",
    re.I,
)
EMAIL_RE = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I)
MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s\-]?|91[\s\-])?([6-9]\d{9})(?!\d)")
SKIP_EMAIL_DOMAIN = (
    "example.com", "example.org", "sentry.io", "wixpress.com", "schema.org",
    "google.com", "gstatic.com", "facebook.com", "twitter.com",
)
SKIP_LOCAL = ("noreply", "no-reply", "donotreply", "example")

SCHEMA = """
CREATE TABLE IF NOT EXISTS dept_sites (
    host TEXT PRIMARY KEY,
    name TEXT,
    url TEXT NOT NULL,
    source TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    pages INTEGER NOT NULL DEFAULT 0,
    contacts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    scraped_at TEXT
);
CREATE TABLE IF NOT EXISTS dept_contacts (
    host TEXT NOT NULL,
    org_name TEXT,
    email TEXT NOT NULL DEFAULT '',
    mobile TEXT NOT NULL DEFAULT '',
    source_url TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (host, email, mobile)
);
"""


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = LOGS_DIR / f"igod_emails_{stamp}.log"
    logger = logging.getLogger("igod_emails")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", path)
    return logger


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def host_of(url: str) -> str:
    raw = (url or "").strip().rstrip(").,;")
    if not raw:
        return ""
    if "://" not in raw:
        raw = "http://" + raw
    host = urlparse(raw).netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def parse_starter(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    seeds = []
    seen = set()
    for match in re.finditer(r"https?://[^\s)]+", text):
        url = match.group(0).rstrip(").,;")
        host = host_of(url)
        if not host or host in seen or host in SKIP_HOSTS or "india.gov.in/directory" in url:
            continue
        seen.add(host)
        line_start = text.rfind("\n", 0, match.start()) + 1
        label = text[line_start:match.start()].strip(" :|-\n")
        seeds.append({"name": label[:120] or host, "url": url, "source": "starter-list"})
    return seeds


def igod_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=25,
        verify=False,
    )


def fetch_igod_search(client: httpx.Client, keyword: str) -> list[dict[str, str]]:
    """All website rows for one iGOT keyword search."""
    first = client.get(f"{IGOD}/search", params={"keyword": keyword})
    html = first.text
    count_m = re.search(r"var count='(\d+)'", html)
    first_m = re.search(r"var items_on_first_page = '(\d+)'", html)
    count = int(count_m.group(1)) if count_m else 0
    first_n = int(first_m.group(1)) if first_m else 12
    rows = _igod_rows(html)
    start = first_n
    while start < count:
        limit = min(20, count - start)
        more = client.get(
            f"{IGOD}/organization/search_list_more/{start}/{limit}",
            params={"keyword": keyword},
            headers={"X-Requested-With": "XMLHttpRequest", "Referer": str(first.url)},
        )
        extra = _igod_rows(more.text)
        if not extra:
            break
        rows.extend(extra)
        start += limit
        time.sleep(0.4)
    return rows


def _igod_rows(html: str) -> list[dict[str, str]]:
    out = []
    for match in re.finditer(
        r'<a href="(https?://[^"]+)" class="search-title"[^>]*>\s*(.*?)\s*<',
        html,
        re.S,
    ):
        url = unescape(match.group(1)).strip()
        name = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", match.group(2)))).strip()
        if "igod.gov.in" in url or not name:
            continue
        out.append({"name": name[:160], "url": url, "source": "igod"})
    return out


def fetch_igod_listing(client: httpx.Client, page_url: str) -> list[dict[str, str]]:
    """Every external website on one iGOT organizations page, including later pages."""
    first = client.get(page_url)
    html = first.text
    rows = _igod_rows(html)

    def _int(pattern: str, default: int = 0) -> int:
        match = re.search(pattern, html)
        return int(match.group(1)) if match else default

    count = _int(r"var count='(\d+)'")
    first_n = _int(r"var items_on_first_page = '(\d+)'", len(rows) or 25)
    per_page = _int(r"var per_page = '(\d+)'", 5)
    total_pages = _int(r"var total_pages='(\d+)'")
    if count <= first_n or total_pages <= 1 or per_page <= 0:
        return rows
    base = page_url.rstrip("/").removesuffix("/organizations")
    for page in range(1, total_pages + 1):
        start = ((page - 1) * per_page) + first_n
        if start >= count:
            break
        limit = count - start if page == total_pages else per_page
        if limit <= 0:
            break
        more = client.get(
            f"{base}/organizations_list_more/{start}/{limit}",
            params={"keyword": ""},
            headers={"X-Requested-With": "XMLHttpRequest", "Referer": page_url},
        )
        extra = _igod_rows(more.text)
        if not extra:
            break
        rows.extend(extra)
        time.sleep(0.3)
    return rows


def state_listing_urls(client: httpx.Client) -> list[str]:
    states = client.get(f"{IGOD}/sg/states")
    codes = []
    for code in re.findall(r"https://igod\.gov\.in/sg/([A-Z]{2})/categories", states.text):
        if code not in codes:
            codes.append(code)
    urls = []
    for code in codes:
        page = client.get(f"{IGOD}/sg/{code}/categories")
        for part in re.split(r"<h3>", page.text, flags=re.I)[1:]:
            title = re.sub(r"<[^>]+>", " ", part.split("</h3>", 1)[0])
            title = re.sub(r"\s+", " ", unescape(title)).strip()
            if re.search(r"district", title, re.I) or not STATE_HEADING.search(title):
                continue
            for match in re.finditer(r'href="(https://igod\.gov\.in/[^"]+/organizations)"', part):
                if match.group(1) not in urls:
                    urls.append(match.group(1))
        time.sleep(0.2)
    return urls


def discover_expanded(client: httpx.Client, logger: logging.Logger) -> list[dict[str, str]]:
    """Union ministries and departments, plus priority state department sites."""
    seeds = []
    seen = set()

    def add(rows: list[dict[str, str]], require_priority: bool) -> None:
        for row in rows:
            host = host_of(row["url"])
            if not host or host in seen or host in SKIP_HOSTS:
                continue
            if require_priority and not STATE_KEEP.search(row["name"]):
                continue
            seen.add(host)
            seeds.append({**row, "source": "expanded-list"})

    for page_url in UNION_LISTINGS:
        try:
            rows = fetch_igod_listing(client, page_url)
        except Exception as exc:
            logger.info("iGOT listing failed %s (%s)", page_url, exc)
            continue
        logger.info("iGOT %s -> %s websites", page_url.rsplit("/", 2)[-2], len(rows))
        add(rows, require_priority=False)
        time.sleep(0.4)
    try:
        listings = state_listing_urls(client)
    except Exception as exc:
        logger.info("State listings failed (%s)", exc)
        listings = []
    logger.info("State department listings: %s", len(listings))
    for page_url in listings:
        try:
            rows = fetch_igod_listing(client, page_url)
        except Exception as exc:
            logger.info("iGOT listing failed %s (%s)", page_url, exc)
            continue
        before = len(seeds)
        add(rows, require_priority=True)
        logger.info("iGOT %s -> %s websites, %s kept", page_url, len(rows), len(seeds) - before)
        time.sleep(0.3)
    return seeds


def queue_seeds(conn: sqlite3.Connection, seeds: list[dict[str, str]]) -> int:
    added = 0
    for seed in seeds:
        host = host_of(seed["url"])
        if not host:
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO dept_sites (host, name, url, source) VALUES (?, ?, ?, ?)",
            (host, seed["name"], seed["url"], seed["source"]),
        )
        added += cur.rowcount
    conn.commit()
    return added


_AT_BRACKET = r"(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\})"
_DOT_WORD = r"(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|\bdot\b)"
_OBFUSCATED_EMAIL = re.compile(
    rf"""(?ix)
    (?<![\w.+-])
    (?P<local>[a-z0-9][a-z0-9._%+\-]{{0,62}})
    \s*
    (?:
        {_AT_BRACKET}
        \s*
        (?P<dom_bracket>
            [a-z0-9-]+
            (?: \s* (?: {_DOT_WORD} | \. ) \s* [a-z0-9-]+ ){{1,6}}
        )
      |
        \bat\b (?:\s+the\s+rate)?
        \s*
        (?P<dom_word>
            [a-z0-9-]+
            (?: \s* {_DOT_WORD} \s* [a-z0-9-]+ ){{1,6}}
        )
    )
    (?![\w-])
    """
)
_SKIP_OBFUSCATED_LOCAL = {
    "a", "an", "the", "and", "or", "of", "for", "to", "in", "on", "at", "by",
    "from", "with", "us", "we", "our", "you", "your", "me", "my", "it", "this",
    "that", "is", "are", "be", "as", "if", "not", "please", "click", "here",
    "see", "call", "visit", "reach", "write", "send", "available", "office",
}


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<script\b.*?>.*?</script>", " ", html)
    html = re.sub(r"(?is)<style\b.*?>.*?</style>", " ", html)
    html = re.sub(r"(?is)<[^>]+>", " ", html)
    return unescape(html)


def compact_obfuscation(text: str) -> str:
    text = re.sub(r"\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}", "@", text, flags=re.I)
    text = re.sub(r"\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}", ".", text, flags=re.I)
    return text


def _unwrap_domain(domain: str) -> str:
    domain = re.sub(r"\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}|\bdot\b|\.)\s*", ".", domain, flags=re.I)
    return re.sub(r"\.+", ".", domain).strip(".")


def obfuscated_emails(text: str) -> list[str]:
    found = []
    for match in _OBFUSCATED_EMAIL.finditer(text):
        local = match.group("local").strip(".").lower()
        if local in _SKIP_OBFUSCATED_LOCAL:
            continue
        domain = _unwrap_domain(match.group("dom_bracket") or match.group("dom_word"))
        if not re.search(r"\.[a-z]{2,}$", domain, re.I):
            continue
        found.append(f"{local}@{domain.lower()}")
    return found


def keep_email(email: str) -> bool:
    email = email.strip().lower().rstrip(".")
    if not EMAIL_RE.fullmatch(email) or len(email) > 80:
        return False
    local, _, domain = email.partition("@")
    if any(bad in domain for bad in SKIP_EMAIL_DOMAIN):
        return False
    if any(local.startswith(bad) for bad in SKIP_LOCAL):
        return False
    if domain.endswith((".png", ".jpg", ".gif", ".css", ".js")):
        return False
    return True


def extract_contacts(html: str) -> list[dict[str, str]]:
    text = html_to_text(html)
    emails = []
    seen = set()
    for raw in list(EMAIL_RE.findall(compact_obfuscation(text))) + obfuscated_emails(text):
        email = raw.lower().rstrip(".")
        if email in seen or not keep_email(email):
            continue
        seen.add(email)
        emails.append(email)
    mobiles = []
    seen_m = set()
    for match in MOBILE_RE.finditer(text):
        number = match.group(1)
        if number in seen_m:
            continue
        seen_m.add(number)
        mobiles.append(number)
    rows = [{"email": email, "mobile": ""} for email in emails]
    if not rows and mobiles:
        rows = [{"email": "", "mobile": number} for number in mobiles]
    elif rows and mobiles:
        rows[0]["mobile"] = mobiles[0]
    return rows


def fetch(client: httpx.Client, url: str, timeout: float) -> tuple[str, str]:
    try:
        resp = client.get(url, timeout=timeout)
    except Exception:
        return "", url
    ctype = (resp.headers.get("content-type") or "").lower()
    if resp.status_code >= 400 or ("html" not in ctype and "text" not in ctype and ctype):
        return "", str(resp.url)
    return resp.text[:500_000], str(resp.url)


def contact_links(html: str, base: str) -> list[str]:
    found = []
    for match in re.finditer(r'(?i)<a\s[^>]*href=["\']([^"\']+)["\']', html):
        href = unescape(match.group(1)).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(base, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        if not CONTACT_HINT.search(parsed.path + " " + href):
            continue
        clean = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if clean not in found:
            found.append(clean)
    return found[:12]


def scrape_site(client: httpx.Client, url: str, timeout: float, max_pages: int) -> tuple[list[dict[str, str]], int, str]:
    html, final = fetch(client, url, timeout)
    if not html:
        alt = url.replace("https://", "http://", 1) if url.startswith("https://") else url.replace("http://", "https://", 1)
        html, final = fetch(client, alt, timeout)
    if not html:
        return [], 0, "unreachable"
    base_host = host_of(final or url)
    pages = [(html, final or url)]
    extra = contact_links(html, final or url)
    root = f"{urlparse(final or url).scheme}://{urlparse(final or url).netloc}"
    for path in CONTACT_PATHS:
        extra.append(root + path)
    seen = { (final or url).rstrip("/") }
    for page_url in extra:
        if len(pages) >= max_pages:
            break
        if host_of(page_url) != base_host and not host_of(page_url).endswith("." + base_host):
            continue
        if page_url.rstrip("/") in seen:
            continue
        seen.add(page_url.rstrip("/"))
        page_html, page_final = fetch(client, page_url, timeout)
        if page_html:
            pages.append((page_html, page_final or page_url))
    found: dict[tuple[str, str], dict[str, str]] = {}
    for page_html, page_url in pages:
        for rec in extract_contacts(page_html):
            found.setdefault((rec["email"], rec["mobile"]), {**rec, "source_url": page_url})
    return list(found.values()), len(pages), ""


def claim(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    rows = conn.execute(
        "SELECT host, name, url FROM dept_sites WHERE status='pending' ORDER BY source='starter-list' DESC, host LIMIT ?",
        (limit,),
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE dept_sites SET status='running' WHERE host=?",
            [(r["host"],) for r in rows],
        )
        conn.commit()
    return rows


def save_contacts(conn: sqlite3.Connection, host: str, name: str, contacts: list[dict[str, str]]) -> int:
    n = 0
    for rec in contacts:
        if not rec.get("email") and not rec.get("mobile"):
            continue
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO dept_contacts (host, org_name, email, mobile, source_url)
            VALUES (?, ?, ?, ?, ?)
            """,
            (host, name, rec.get("email") or "", rec.get("mobile") or "", rec.get("source_url") or ""),
        )
        n += cur.rowcount
    return n


def print_status(conn: sqlite3.Connection) -> None:
    print("iGOT department contacts:")
    for status, n in conn.execute("SELECT status, COUNT(*) FROM dept_sites GROUP BY 1"):
        print(f"  sites {status:12} {n}")
    emails = conn.execute("SELECT COUNT(*) FROM dept_contacts WHERE email != ''").fetchone()[0]
    mobiles = conn.execute("SELECT COUNT(*) FROM dept_contacts WHERE mobile != ''").fetchone()[0]
    print(f"  rows with email   {emails}")
    print(f"  rows with mobile  {mobiles}")


def export_csv(conn: sqlite3.Connection, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT org_name, host, email, mobile, source_url, found_at
        FROM dept_contacts
        WHERE email != '' OR mobile != ''
        ORDER BY org_name, email
        """
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["org_name", "host", "email", "mobile", "source_url", "found_at"])
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape emails and mobiles from iGOT department websites")
    parser.add_argument("--starter", type=Path, default=STARTER_LIST)
    parser.add_argument("--expanded", type=Path, default=None, help="Expanded discovery list; pulls iGOT ministry, department and priority state sites")
    parser.add_argument("--limit", type=int, default=0, help="Sites this run (0 = all pending)")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--max-pages", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=12)
    parser.add_argument("--no-igod-search", action="store_true", help="Use only the starter list")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--export", type=Path, default=None)
    args = parser.parse_args()

    conn = connect()
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        n = export_csv(conn, args.export)
        print(f"Exported {n} contacts -> {args.export}")
        return 0

    logger = setup_logging()
    seeds = parse_starter(args.starter)
    logger.info("Starter list: %s websites", len(seeds))
    if args.expanded:
        seeds.extend(parse_starter(args.expanded))
        try:
            with igod_client() as client:
                seeds.extend(discover_expanded(client, logger))
        except Exception as exc:
            logger.info("Expanded iGOT discovery skipped (%s).", exc)
    elif not args.no_igod_search:
        try:
            with igod_client() as client:
                for keyword in IGOD_SEARCHES:
                    found = fetch_igod_search(client, keyword)
                    logger.info("iGOT %r -> %s websites", keyword, len(found))
                    seeds.extend(found)
                    time.sleep(0.5)
        except Exception as exc:
            logger.info("iGOT search skipped (%s). Continuing with the starter list.", exc)
    added = queue_seeds(conn, seeds)
    pending = conn.execute("SELECT COUNT(*) FROM dept_sites WHERE status='pending'").fetchone()[0]
    logger.info("Queued %s new sites. Pending %s", added, pending)
    conn.execute("UPDATE dept_sites SET status='pending' WHERE status='running'")
    conn.commit()

    target = pending if args.limit <= 0 else min(args.limit, pending)
    done = found_sites = 0
    workers = max(1, args.workers)

    def run_one(row: sqlite3.Row) -> dict:
        with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, verify=False) as client:
            contacts, pages, error = scrape_site(client, row["url"], args.timeout, args.max_pages)
        return {"row": row, "contacts": contacts, "pages": pages, "error": error}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        while done < target:
            batch = claim(conn, min(workers * 2, target - done))
            if not batch:
                break
            for result in pool.map(run_one, batch):
                row = result["row"]
                contacts = result["contacts"]
                save_contacts(conn, row["host"], row["name"], contacts)
                total = conn.execute(
                    "SELECT COUNT(*) FROM dept_contacts WHERE host=?",
                    (row["host"],),
                ).fetchone()[0]
                status = "found" if total else "none"
                conn.execute(
                    """
                    UPDATE dept_sites
                    SET status=?, pages=?, contacts=?, last_error=?, scraped_at=datetime('now')
                    WHERE host=?
                    """,
                    (status, result["pages"], total, result["error"] or None, row["host"]),
                )
                conn.commit()
                done += 1
                if contacts:
                    found_sites += 1
                    preview = ", ".join(
                        c["email"] or c["mobile"] for c in contacts[:6]
                    )
                    logger.info("[%s/%s] %s -> %s", done, target, row["name"][:55], preview)
                else:
                    logger.info("[%s/%s] none  %s (%s)", done, target, row["name"][:55], result["error"] or "no email or mobile")
    print_status(conn)
    logger.info("This run: %s sites, %s with an email or mobile", done, found_sites)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
