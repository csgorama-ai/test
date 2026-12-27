#!/usr/bin/env python3
"""Scrape Indian college postal addresses for envelope labels.

Writes college_postal_addresses in faculty_emails.db. Label format:

    E-Cell, Care of Director
    <College Name>
    <street>
    <District>
    <State> – <PIN>
    Phone: <number>   # when available from college_phones.db

    python3 find_college_addresses.py
    python3 find_college_addresses.py --limit 100
    python3 find_college_addresses.py --status
    python3 find_college_addresses.py --sample
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

import project_paths  # noqa: F401
from project_paths import (
    CONFIG_DIR,
    DEFAULT_DB,
    LOGS_DIR,
    ensure_dirs,
    resolve_db_path,
    resolve_project_path,
)

from address_db import (
    ADDRESSEE_DEFAULT,
    address_stats,
    claim_colleges,
    count_pending,
    finish_college,
    format_label_text,
    init_address_schema,
    save_address,
)
from address_extract import extract_address_from_html, pick_phone_for_college
from email_extract import classify_page, extract_links, normalize_web_url, same_registrable_host

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

DEFAULT_CONFIG = CONFIG_DIR / "address_config.json"
DEFAULT_PHONES_DB = Path(
    "/Users/sandeepjain/Downloads/Claudes/CollegePhoneNumbers/data/college_phones.db"
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=120, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=120000")
    return conn


class _ElapsedFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        secs = int(record.relativeCreated / 1000)
        record.elapsed = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        return super().format(record)


def setup_logging() -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"college_addresses_{stamp}.log"
    logger = logging.getLogger("college_addresses")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def fetch_html(client: httpx.Client, url: str, timeout: float) -> tuple[Optional[str], Optional[int], str]:
    try:
        resp = client.get(url, timeout=timeout)
        ctype = (resp.headers.get("content-type") or "").lower()
        if resp.status_code >= 400:
            return None, resp.status_code, str(resp.url)
        if "html" not in ctype and "text/" not in ctype and ctype:
            return None, resp.status_code, str(resp.url)
        return resp.text[:400_000], resp.status_code, str(resp.url)
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def _other_scheme(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(scheme="https" if parsed.scheme == "http" else "http"))


def contact_pages(html: str, base_url: str, cfg: dict[str, Any]) -> list[str]:
    try:
        links = extract_links(html, base_url)
        urls = list(dict.fromkeys(links.faculty_urls + links.other_urls))
    except ValueError:
        urls = []
    contact = [u for u in urls if classify_page(u) in {"contact", "about"}]
    if not contact:
        root = urlunparse(urlparse(base_url)._replace(path="/", params="", query="", fragment=""))
        contact = [urljoin(root, p.lstrip("/")) for p in cfg.get("contact_paths") or []]
    return contact


def scrape_one(
    college: dict[str, Any],
    cfg: dict[str, Any],
    phones_db: Path,
) -> dict[str, Any]:
    name = (college.get("name") or "").strip()
    district = (college.get("district") or "").strip()
    state = (college.get("state") or "").strip()
    phones_conn = None
    if phones_db.is_file():
        try:
            phones_conn = sqlite3.connect(f"file:{phones_db}?mode=ro", uri=True, timeout=30)
        except sqlite3.Error:
            phones_conn = None
    phone = pick_phone_for_college(phones_conn, college.get("aishe_code") or "")
    if phones_conn:
        phones_conn.close()

    url = normalize_web_url(college.get("web_url"))
    if not url:
        label = format_label_text(name, district=district, state=state, phone=phone)
        return {
            "college": college,
            "status": "no_website",
            "street_line": "",
            "pin": "",
            "phone": phone,
            "label_text": label,
            "source_url": "",
        }

    timeout = float(cfg.get("timeout_seconds") or 20)
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(headers=headers, verify=False, follow_redirects=True) as client:
        html, code, final = fetch_html(client, url, timeout)
        if html is None:
            html, code, final = fetch_html(client, _other_scheme(url), timeout)
        if html is None:
            label = format_label_text(name, district=district, state=state, phone=phone)
            return {
                "college": college,
                "status": "failed",
                "street_line": "",
                "pin": "",
                "phone": phone,
                "label_text": label,
                "source_url": "",
                "error": final if code is None else f"HTTP {code}",
            }

        base = final or url
        best = extract_address_from_html(html, college_name=name, district=district, state=state)
        source_url = base
        pages, max_pages = 1, int(cfg.get("max_pages_per_college") or 4)
        for page_url in contact_pages(html, base, cfg):
            if pages >= max_pages:
                break
            if not same_registrable_host(base, page_url):
                continue
            page_html, page_code, page_final = fetch_html(client, page_url, timeout)
            if page_html is None or (page_code or 0) >= 400:
                continue
            pages += 1
            cand = extract_address_from_html(
                page_html, college_name=name, district=district, state=state,
            )
            if cand.get("pin") and (
                not best.get("pin") or (cand.get("street_line") and not best.get("street_line"))
            ):
                best = cand
                source_url = page_final or page_url
            elif cand.get("street_line") and not best.get("street_line"):
                best = cand
                source_url = page_final or page_url

    pin = (best.get("pin") or "").strip()
    street = (best.get("street_line") or "").strip()
    label = format_label_text(
        name,
        street_line=street,
        district=district,
        state=state,
        pin=pin,
        phone=phone,
    )
    status = "found" if pin else "none"
    return {
        "college": college,
        "status": status,
        "street_line": street,
        "pin": pin,
        "phone": phone,
        "label_text": label,
        "source_url": source_url,
        "pages": pages,
    }


def print_status(conn: sqlite3.Connection) -> None:
    stats = address_stats(conn)
    print("College postal address scrape:")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    sample = conn.execute(
        "SELECT college_name, pin, phone, label_text FROM college_postal_addresses "
        "WHERE pin IS NOT NULL AND TRIM(pin) != '' ORDER BY scraped_at DESC LIMIT 3"
    ).fetchall()
    if sample:
        print("\nRecent labels:")
        for r in sample:
            print("-" * 40)
            print(r["label_text"])


def print_sample_preview(conn: sqlite3.Connection, phones_db: Path) -> None:
    """Show what the first queued college's label will look like (no network)."""
    row = conn.execute(
        """
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url
        FROM address_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending'
        ORDER BY
            CASE WHEN c.web_url IS NOT NULL AND TRIM(c.web_url) != '' THEN 0 ELSE 1 END,
            c.aishe_code
        LIMIT 1
        """
    ).fetchone()
    if not row:
        # any college
        row = conn.execute(
            "SELECT aishe_code, name, state, district, web_url FROM colleges "
            "WHERE name IS NOT NULL ORDER BY aishe_code LIMIT 1"
        ).fetchone()
    phones_conn = None
    if phones_db.is_file():
        phones_conn = sqlite3.connect(f"file:{phones_db}?mode=ro", uri=True)
    phone = pick_phone_for_college(phones_conn, row["aishe_code"]) if row else ""
    if phones_conn:
        phones_conn.close()
    label = format_label_text(
        row["name"],
        street_line="[street / locality — filled after website scrape]",
        district=row["district"] or "",
        state=row["state"] or "",
        pin="[PIN — filled after website scrape]",
        phone=phone,
    )
    print("Sample envelope label (preview — street/PIN filled by scrape):\n")
    print(label)
    print()
    print(f"College: {row['name']}")
    print(f"Website: {row['web_url'] or '(none)'}")
    print(f"Phone DB hit: {phone or '(none yet)'}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Scrape college postal addresses for envelope labels")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--phones-db", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--state", nargs="+", default=None)
    parser.add_argument("--district", nargs="+", default=None)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--sample", action="store_true", help="Print first label preview and exit")
    args = parser.parse_args()

    cfg = load_config(resolve_project_path(args.config))
    db_path = resolve_db_path(args.db or cfg.get("db_path") or DEFAULT_DB)
    phones_db = Path(
        args.phones_db
        or cfg.get("phones_db_path")
        or DEFAULT_PHONES_DB
    )

    conn = connect(db_path)
    init_address_schema(conn)

    if args.sample:
        print_sample_preview(conn, phones_db)
        return 0
    if args.status:
        print_status(conn)
        return 0

    logger = setup_logging()
    if phones_db.is_file():
        logger.info("Phones DB: %s", phones_db)
    else:
        logger.info("Phones DB not found (%s) — labels without Phone line", phones_db)

    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 4)
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)
    logger.info("Workers %s | limit %s | pending %s | this run %s", workers, limit or "all", pending, target)

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: college postal address scrape",
            f"This run: {target} colleges ({pending} pending)\nntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )

    done = found = 0
    started = time.time()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        while not limit or done < limit:
            take = workers * 4 if not limit else min(workers * 4, limit - done)
            batch = claim_colleges(conn, take, args.state, args.district)
            if not batch:
                logger.info("No pending colleges left.")
                break
            # Row objects are not ideal across threads — pass plain dicts.
            college_dicts = [dict(c) for c in batch]
            futures = [
                pool.submit(scrape_one, college, cfg, phones_db)
                for college in college_dicts
            ]
            for fut in futures:
                res = fut.result()
                college = res["college"]
                done += 1
                status = res["status"]
                if status == "found":
                    found += 1
                save_address(
                    conn,
                    {
                        "aishe_code": college["aishe_code"],
                        "college_name": college["name"],
                        "addressee": ADDRESSEE_DEFAULT,
                        "street_line": res.get("street_line") or "",
                        "district": college["district"] or "",
                        "state": college["state"] or "",
                        "pin": res.get("pin") or "",
                        "phone": res.get("phone") or "",
                        "label_text": res["label_text"],
                        "source_url": res.get("source_url") or "",
                        "status": status if status in {"found", "none"} else status,
                    },
                )
                finish_college(
                    conn,
                    college["aishe_code"],
                    status if status in {"found", "none", "no_website", "failed"} else "failed",
                    res.get("error"),
                )
                conn.commit()
                serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                pin = res.get("pin") or "-"
                logger.info(
                    "%s %-6s PIN=%-6s %-50s",
                    serial, status, pin, (college["name"] or "")[:50],
                )
                if progress_every and done % progress_every == 0:
                    hours = max((time.time() - started) / 3600, 1e-6)
                    rate = done / hours
                    left_h = (target - done) / rate if rate else 0
                    msg = (
                        f"Progress: {done}/{target} ({100 * done / max(target, 1):.1f}%) | "
                        f"with PIN {found} ({100 * found / done if done else 0:.0f}%) | "
                        f"{rate:.0f}/h | ~{left_h:.1f} h left"
                    )
                    logger.info(msg)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"Addresses: {done}/{target} colleges",
                            msg,
                            tags="chart_with_upwards_trend",
                        )

    stats = address_stats(conn)
    hours = (time.time() - started) / 3600
    logger.info("SUMMARY | searched %s | with PIN %s | %.1f h", done, found, hours)
    for k, v in stats.items():
        logger.info("  %s: %s", k, v)
    conn.close()

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: college postal address scrape",
            f"{done} searched, {found} with PIN in {hours:.1f} h",
            tags="white_check_mark",
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        ntfy_notify(
            "Failed: college postal address scrape",
            f"{type(exc).__name__}: {exc}",
            tags="x",
            priority="high",
        )
        raise
