"""Parallel college website→email enrichment (shared by country enrich_emails_*.py)."""

from __future__ import annotations

import logging
import os
import random
import sqlite3
import ssl
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

DEFAULT_WORKERS = 15
EMAIL_REGEX = r"[a-zA-Z0-9_.+-]{1,64}@[a-zA-Z0-9-]{1,255}\.[a-zA-Z0-9-.]{2,10}"

DEFAULT_BAD = [
    "example",
    "yourname",
    "@2x.",
    "@3x.",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    "sentry",
]
DEFAULT_INVALID_DOMAINS = [
    "ilmkidunya.com",
    "hamariweb.com",
    "scribd.com",
    "yandex.com",
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "justdial.com",
    "shiksha.com",
    "tiktok.com",
    "academia.edu",
]


def extract_email_from_html(html_content: str, bad_substrings=None) -> str:
    import re

    bad = bad_substrings or DEFAULT_BAD
    emails = re.findall(EMAIL_REGEX, html_content)
    valid = []
    for e in emails:
        el = e.lower()
        if any(b in el for b in bad):
            continue
        valid.append(el)
    if not valid:
        return ""
    return max(set(valid), key=valid.count)


def fetch_email_for_college(
    website: str,
    *,
    logger: logging.Logger,
    invalid_domains=None,
) -> str:
    inv = invalid_domains or DEFAULT_INVALID_DOMAINS
    for d in inv:
        if d in website.lower():
            logger.info("Skipping directory/social site: %s", website)
            return ""
    if not website.startswith("http"):
        website = "https://" + website
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(
        website,
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12, context=ctx) as response:
            html = response.read(250_000).decode("utf-8", errors="ignore")
            return extract_email_from_html(html)
    except Exception as e:
        logger.error("Failed to fetch %s: %s", website, e)
        return ""


def run_college_email_enrich(
    *,
    db_path: str,
    table: str,
    id_col: str,
    name_col: str,
    website_col: str,
    label: str,
    limit: int = 0,
    workers: int = DEFAULT_WORKERS,
    fetch_fn: Optional[Callable[[str], str]] = None,
) -> None:
    """Process all pending website→email gaps with a thread pool."""
    sys.path.insert(
        0, os.path.abspath(os.path.join(os.path.dirname(__file__)))
    )
    from console_progress import ConsoleProgress, ConsoleProgressLogHandler

    workers = max(1, int(workers))
    conn = sqlite3.connect(db_path, timeout=60.0)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    sql = (
        f"SELECT {id_col} AS id, {name_col} AS name, {website_col} AS website "
        f"FROM {table} "
        f"WHERE {website_col} IS NOT NULL AND TRIM(COALESCE({website_col}, '')) != '' "
        f"AND (email IS NULL OR TRIM(COALESCE(email, '')) = '')"
    )
    if limit > 0:
        sql += " LIMIT ?"
        rows = cur.execute(sql, (limit,)).fetchall()
    else:
        rows = cur.execute(sql).fetchall()
    colleges = [(r["id"], r["name"], r["website"]) for r in rows]
    conn.close()
    total = len(colleges)

    logger = logging.getLogger(label.replace(" ", "_").lower())
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    progress = ConsoleProgress(total, label=label)
    logger.addHandler(ConsoleProgressLogHandler(progress))
    logger.info(
        "Found %s colleges | workers=%s limit=%s",
        total,
        workers,
        "all" if limit <= 0 else limit,
    )
    if total == 0:
        return

    fetch = fetch_fn or (
        lambda w: fetch_email_for_college(w, logger=logger)
    )
    updated = 0
    lock_conn = sqlite3.connect(db_path, timeout=60.0, check_same_thread=False)
    import threading

    db_lock = threading.Lock()

    def one(item):
        cid, name, website = item
        logger.info("Checking: %s -> %s", name, website)
        email = fetch(website) or ""
        with db_lock:
            if email:
                lock_conn.execute(
                    f"UPDATE {table} SET email = ? WHERE {id_col} = ?",
                    (email, cid),
                )
            else:
                lock_conn.execute(
                    f"UPDATE {table} SET email = 'NONE_FOUND' WHERE {id_col} = ?",
                    (cid,),
                )
            lock_conn.commit()
        if email:
            logger.info(" -> Found Email: %s", email)
            return 1
        logger.info(" -> No email found. Marking NONE_FOUND.")
        return 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(one, item) for item in colleges]
        for fut in as_completed(futs):
            try:
                updated += int(fut.result() or 0)
            except Exception as e:
                logger.error("Worker failed: %s", e)
            progress.record_done()
            time.sleep(random.uniform(0.05, 0.2))

    lock_conn.close()
    logger.info("Done! Found emails for %s out of %s processed.", updated, total)
