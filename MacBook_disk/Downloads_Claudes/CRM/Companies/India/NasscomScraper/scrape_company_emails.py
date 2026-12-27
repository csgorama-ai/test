"""Scrape Nasscom company websites for email addresses.

Reads companies from nasscom_companies.db, crawls each homepage +
contact/about/team pages, extracts emails into company_emails with resume support.

Pattern follows CRM\Colleges/AISHE faculty email scraper.
"""

from __future__ import annotations

import argparse
import csv
import logging
import socket
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
import urllib3

import project_paths  # noqa: F401
from database import (
    claim_next_companies,
    ensure_queue,
    init_db,
    mark_done,
    mark_failed,
    mark_skipped,
    peek_next_companies,
    reset_failed,
    save_emails,
    save_visited_page,
    stats,
)
from email_extract import (
    classify_page,
    extract_emails_from_html,
    extract_links,
    is_allowed_contact_email,
    normalize_web_url,
    prioritize_urls,
)
from project_paths import (
    DEFAULT_DB,
    LOGS_DIR,
    OUTPUT_DIR,
    PROJECT_ROOT,
    ensure_dirs,
)

USER_AGENT = (
    "Mozilla/5.0 (compatible; NasscomResearchBot/1.0; "
    "+https://local.research; company contact discovery)"
)

# High-value pages first — visited before the homepage in the crawl queue.
PROBE_PATHS = (
    "/contact",
    "/contact/",
    "/contact-us",
    "/contactus",
    "/get-in-touch",
    "/reach-us",
    "/enquiry",
    "/inquiry",
    "/about",
    "/about-us",
    "/aboutus",
    "/careers",
    "/career",
    "/jobs",
    "/join-us",
    "/team",
    "/our-team",
    "/leadership",
    "/management",
    "/people",
    "/partners",
    "/partnerships",
    "/partner",
    "/media",
    "/press",
    "/newsroom",
    "/support",
    "/help",
    "/privacy",
    "/privacy-policy",
    "/legal",
    "/terms",
    "/investors",
    "/investor-relations",
)

SKIP_DOMAINS = (
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "linkedin.com",
    "youtube.com",
    "x.com",
    "blogspot.com",
    "wordpress.com",
    "wa.me",
    "nasscom.in",
)

SUMMARY_WIDTH = 62


class SiteUnreachable(Exception):
    """Expected failure when DNS/connect fails for every probe."""


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"scrape_emails_{stamp}.log"
    logger = logging.getLogger("nasscom_email_scrape")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.info("Log file: %s", log_path)
    return logger


def log_summary(
    logger: logging.Logger,
    *,
    title: str,
    current: dict[str, Any] | None = None,
    cumulative: dict[str, Any],
    footer: str | None = None,
) -> None:
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | %s", title)
    logger.info("=" * SUMMARY_WIDTH)
    if current:
        logger.info("Current run")
        for key, value in current.items():
            logger.info("  %-22s %s", f"{key}:", value)
        logger.info("-" * SUMMARY_WIDTH)
    logger.info("Cumulative (database)")
    for key, value in cumulative.items():
        logger.info("  %-22s %s", f"{key}:", value)
    if footer:
        logger.info("-" * SUMMARY_WIDTH)
        logger.info("%s", footer)
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("")


def fetch_html(
    client: httpx.Client,
    url: str,
    *,
    timeout: float = 20.0,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    while True:
        try:
            socket.create_connection(("1.1.1.1", 53), timeout=3)
            break
        except OSError:
            logging.getLogger("nasscom_email_scrape").warning(
                "[Network] Internet connection lost. Pausing for 10 seconds..."
            )
            time.sleep(10)

    try:
        resp = client.get(url, follow_redirects=True, timeout=timeout)
        ctype = (resp.headers.get("content-type") or "").lower()
        if "html" not in ctype and "text/" not in ctype and ctype:
            return None, resp.status_code, str(resp.url)
        text = resp.text
        if len(text) > 2_000_000:
            text = text[:2_000_000]
        return text, resp.status_code, str(resp.url)
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def build_seed_urls(base_url: str) -> list[str]:
    """Contact/about probes first, then homepage, then remaining paths."""
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    seeds: list[str] = []
    for path in PROBE_PATHS:
        seeds.append(origin + path)
    seeds.append(base_url.rstrip("/") + "/")
    seeds.append(origin + "/")
    return prioritize_urls(list(dict.fromkeys(seeds)), limit=len(seeds) + 5)


def scrape_one_company(
    client: httpx.Client,
    conn,
    company,
    *,
    max_pages: int,
    delay: float,
    timeout: float,
    dry_run: bool = False,
) -> tuple[int, list[dict]]:
    raw_url = company["link"]
    base = normalize_web_url(raw_url)
    if not base:
        if not dry_run:
            mark_skipped(conn, company["id"], "invalid link")
        return 0, []

    domain = urlparse(base).netloc.lower().removeprefix("www.")
    if any(domain == d or domain.endswith("." + d) for d in SKIP_DOMAINS):
        if not dry_run:
            mark_skipped(conn, company["id"], f"Skipped domain: {domain}")
        return 0, []

    company_id = company["id"]
    queue: list[str] = build_seed_urls(base)
    visited: set[str] = set()
    all_emails: list[dict] = []
    seen_emails: set[str] = set()
    pages_ok = 0
    first_error = None
    logger = logging.getLogger("nasscom_email_scrape")

    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        key = url.rstrip("/").lower()
        if key in visited:
            continue
        visited.add(key)

        if len(visited) % 5 == 0:
            logger.info(
                "  ... tried %s links (successfully loaded %s pages) ...",
                len(visited),
                pages_ok,
            )

        html, status, final = fetch_html(client, url, timeout=timeout)
        page_kind = classify_page(url)

        if html is None:
            if status is None and not first_error:
                first_error = final
            # Do not abort on the first failed probe — try priority paths first.
            if pages_ok == 0 and status is None and len(visited) >= 8:
                break
            if not dry_run:
                save_visited_page(
                    conn,
                    company_id,
                    url,
                    status_code=status,
                    page_kind=page_kind,
                    emails_on_page=0,
                )
            if delay:
                time.sleep(delay)
            continue

        final_url = final if final and final.startswith("http") else url
        emails = extract_emails_from_html(html, final_url, page_kind=page_kind)
        email_dicts = []
        for e in emails:
            if e.email in seen_emails:
                continue
            # Only college / gmail / yahoo / this company's own domain.
            if not is_allowed_contact_email(e.email, site_host=domain):
                continue
            item = {
                "email": e.email,
                "name": e.name,
                "source_url": e.source_url,
                "page_kind": e.page_kind,
            }
            email_dicts.append(item)
            seen_emails.add(e.email)
            all_emails.append(item)

        if not dry_run:
            save_emails(conn, company_id, email_dicts)
            save_visited_page(
                conn,
                company_id,
                final_url,
                status_code=status,
                page_kind=page_kind,
                emails_on_page=len(email_dicts),
            )
        pages_ok += 1

        links = extract_links(html, final_url)
        for nxt in prioritize_urls(links.contact_urls, limit=30):
            k = nxt.rstrip("/").lower()
            if k not in visited and nxt not in queue:
                queue.append(nxt)

        if page_kind == "other" and pages_ok <= 2:
            for nxt in prioritize_urls(links.other_urls, limit=5):
                path = urlparse(nxt).path.strip("/")
                if path.count("/") <= 1:
                    k = nxt.rstrip("/").lower()
                    if k not in visited and nxt not in queue:
                        queue.append(nxt)

        queue = prioritize_urls(queue, limit=max_pages * 2)

        if delay:
            time.sleep(delay)

    if pages_ok == 0 and first_error:
        raise SiteUnreachable(f"Site down or unreachable: {first_error}")

    if not dry_run:
        mark_done(
            conn,
            company_id,
            pages_visited=len(visited),
            emails_found=len(seen_emails),
        )
    return len(visited), all_emails


def export_csv(conn, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT c.id AS company_id, c.name AS company_name, c.link,
               e.email, e.name AS contact_name, e.source_url, e.page_kind, e.found_at
        FROM company_emails e
        JOIN companies c ON c.id = e.company_id
        ORDER BY c.name, e.email
        """
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "company_id",
                "company_name",
                "link",
                "email",
                "contact_name",
                "source_url",
                "page_kind",
                "found_at",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["company_id"],
                    r["company_name"],
                    r["link"],
                    r["email"],
                    r["contact_name"],
                    r["source_url"],
                    r["page_kind"],
                    r["found_at"],
                ]
            )
    return len(rows)


def print_status(conn) -> None:
    s = stats(conn)
    print("Queue / DB stats:")
    for k, v in sorted(s.items()):
        print(f"  {k:20} {v}")
    sample = conn.execute(
        """
        SELECT email, name, source_url FROM company_emails
        ORDER BY id DESC LIMIT 10
        """
    ).fetchall()
    if sample:
        print("\nRecent emails:")
        for r in sample:
            print(f"  {r['email']:40}  {r['name'] or '-':25}  {r['source_url']}")


def main() -> int:
    ensure_dirs()

    parser = argparse.ArgumentParser(
        description="Scrape emails from Nasscom company websites"
    )
    parser.add_argument("--limit", type=int, default=50, help="Companies per run")
    parser.add_argument("--max-pages", type=int, default=25, help="Pages per company")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between requests")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--reset-failed", action="store_true")
    parser.add_argument("--export", type=str, default="", help="Export CSV path")
    args = parser.parse_args()

    conn = init_db()
    ensure_queue(conn)

    if args.status:
        print_status(conn)
        return 0

    if args.reset_failed:
        n = reset_failed(conn)
        print(f"Reset {n} failed/running rows to pending")
        return 0

    if args.export:
        path = Path(args.export)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        n = export_csv(conn, path)
        print(f"Exported {n} emails to {path}")
        return 0

    logger = setup_logging()
    s0 = stats(conn)
    log_summary(
        logger,
        title="overall database status (start)",
        cumulative={
            "Companies:": s0.get("companies", 0),
            "Emails:": s0.get("emails", 0),
            "Queue pending:": s0.get("queue_pending", 0),
            "Queue done:": s0.get("queue_done", 0),
            "Queue failed:": s0.get("queue_failed", 0),
            "Queue skipped:": s0.get("queue_skipped", 0),
        },
        footer=f"DB: {DEFAULT_DB}",
    )

    if args.dry_run:
        companies = peek_next_companies(conn, limit=args.limit)
    else:
        companies = claim_next_companies(conn, limit=args.limit)

    if not companies:
        logger.info("No pending companies with links.")
        return 0

    logger.info(
        "Starting scrape | pending_claimed=%s limit=%s max_pages=%s delay=%ss dry_run=%s",
        len(companies),
        args.limit,
        args.max_pages,
        args.delay,
        args.dry_run,
    )

    processed = 0
    emails_this_run = 0
    failed = 0

    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        verify=False,
        follow_redirects=True,
    ) as client:
        for i, company in enumerate(companies, 1):
            name = (company["name"] or "")[:70]
            logger.info("[%s/%s] id=%s | %s", i, len(companies), company["id"], name)
            logger.info("  URL: %s", company["link"])
            try:
                pages, emails = scrape_one_company(
                    client,
                    conn,
                    company,
                    max_pages=args.max_pages,
                    delay=args.delay,
                    timeout=args.timeout,
                    dry_run=args.dry_run,
                )
                logger.info("  -> pages=%s emails=%s", pages, len(emails))
                for e in emails:
                    logger.info(
                        "  EMAIL: %s | name=%s | source=%s",
                        e["email"],
                        e.get("name") or "-",
                        e["source_url"],
                    )
                processed += 1
                emails_this_run += len(emails)
            except SiteUnreachable as exc:
                failed += 1
                logger.warning("  FAILED: %s", exc)
                if not args.dry_run:
                    mark_failed(conn, company["id"], str(exc))
            except Exception as exc:
                failed += 1
                logger.error("  FAILED: %s", exc)
                if not args.dry_run:
                    mark_failed(conn, company["id"], str(exc))

    s1 = stats(conn)
    log_summary(
        logger,
        title="company website scrape",
        current={
            "Processed:": processed,
            "Failed:": failed,
            "Emails found:": emails_this_run,
        },
        cumulative={
            "Companies:": s1.get("companies", 0),
            "Emails:": s1.get("emails", 0),
            "Queue pending:": s1.get("queue_pending", 0),
            "Queue done:": s1.get("queue_done", 0),
            "Queue failed:": s1.get("queue_failed", 0),
            "Queue skipped:": s1.get("queue_skipped", 0),
        },
    )
    conn.close()
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
