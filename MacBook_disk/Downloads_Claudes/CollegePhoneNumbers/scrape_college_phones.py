"""Scrape phone numbers of Indian colleges from their own websites.

For each college (website from the AISHE colleges DB): fetch the homepage, then its
contact / about pages (links on the homepage, else /contact, /contact-us ...), pull
numbers from tel: links, WhatsApp links and page text, and label each one
mobile / landline / toll_free (phone_extract.py). No search engine is used.
Resumable (phone_scrape_queue).

    python3 scrape_college_phones.py                          # all pending colleges
    python3 scrape_college_phones.py --state Maharashtra --limit 500
    python3 scrape_college_phones.py --status
    python3 scrape_college_phones.py --export output/college_phones.csv --type mobile
    python3 scrape_college_phones.py --export-colleges output/college_contacts.csv
"""

from __future__ import annotations

import argparse
import os
import csv
import json
import logging
import sqlite3
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse, urlunparse

import project_paths  # noqa: F401 — project root, Jobs/ and FacultyScraper on sys.path

import httpx

from email_extract import classify_page, extract_links, normalize_web_url, same_registrable_host
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

from email_notify import Milestones, send_notification
from phone_extract import extract_phones, plan_type
from phones_db import (
    claim_colleges,
    connect,
    count_pending,
    finish_college,
    import_colleges,
    requeue_status,
    save_phones,
    stats,
)
from project_paths import (
    DEFAULT_DB,
    DEFAULT_SCRAPE_CONFIG,
    LOGS_DIR,
    SOURCE_COLLEGES_DB,
    ensure_dirs,
    resolve_project_path,
)

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

SUMMARY_WIDTH = 62
USER_AGENT = (
    "Mozilla/5.0 (compatible; CRM/CollegesResearchBot/1.0; "
    "+https://local.research; academic contact discovery)"
)
_TYPE_ORDER = {"landline": 0, "mobile": 1, "toll_free": 2}


def load_scrape_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class _ElapsedFormatter(logging.Formatter):
    """Adds +H:MM:SS since the script started after the timestamp."""

    def format(self, record: logging.LogRecord) -> str:
        secs = int(record.relativeCreated / 1000)
        record.elapsed = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        return super().format(record)


def clear_terminal() -> None:
    """Clear visible screen and scrollback (macOS Terminal / iTerm RAM fix)."""
    try:
        if not sys.stdout.isatty():
            return
        # ESC[3J = scrollback, ESC[H = home, ESC[2J = clear screen
        sys.stdout.write("\033[3J\033[H\033[2J")
        sys.stdout.flush()
    except Exception:
        pass


class _ConsoleRefreshHandler(logging.StreamHandler):
    """Clear Terminal every N lines (the log file keeps the full history)."""

    def __init__(self, every: int, progress_state: dict):
        super().__init__(sys.stdout)
        self.every = max(0, int(every))
        self.progress_state = progress_state
        self._lines_since_clear = 0

    def emit(self, record: logging.LogRecord) -> None:
        if self.every and self._lines_since_clear >= self.every:
            clear_terminal()
            done, total = self.progress_state.get("done", 0), self.progress_state.get("total", 0)
            pct = 100 * done / total if total else 0.0
            self.stream.write(
                f"{time.strftime('%Y-%m-%d %H:%M:%S')} | === College phone scrape | console refreshed "
                f"(every {self.every} lines) | {done}/{total} ({pct:.1f}%) | log: {self.progress_state.get('log')} ===\n"
            )
            self._lines_since_clear = 0
        super().emit(record)
        self._lines_since_clear += 1


def setup_logging(terminal_refresh: int, progress_state: dict) -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"college_phones_{stamp}.log"
    progress_state["log"] = log_path.name
    logger = logging.getLogger("college_phones")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"),
                    _ConsoleRefreshHandler(terminal_refresh, progress_state)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def fetch_html(
    client: httpx.Client,
    url: str,
    *,
    timeout: float = 20.0,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    try:
        resp = client.get(url, follow_redirects=True, timeout=timeout)
        ctype = (resp.headers.get("content-type") or "").lower()
        if "html" not in ctype and "text/" not in ctype and ctype:
            return None, resp.status_code, str(resp.url)
        text = resp.text
        if len(text) > 400_000:
            text = text[:400_000]
        return text, resp.status_code, str(resp.url)
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def _other_scheme(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(scheme="https" if parsed.scheme == "http" else "http"))


def contact_pages(html: str, base_url: str, cfg: dict[str, Any]) -> list[str]:
    """Contact pages first, then about pages, from the homepage links; guessed
    /contact paths when the homepage links to none."""
    try:
        links = extract_links(html, base_url)
        urls = list(dict.fromkeys(links.faculty_urls + links.other_urls))
    except ValueError:
        urls = []
    for u in list(urls):
        try:
            urlparse(u).hostname
        except ValueError:
            urls.remove(u)
    contact = [u for u in urls if classify_page(u) == "contact"]
    about = [u for u in urls if classify_page(u) == "about"]
    if not contact:
        root = urlunparse(urlparse(base_url)._replace(path="/", params="", query="", fragment=""))
        contact = [urljoin(root, p.lstrip("/")) for p in cfg.get("contact_paths") or []]
    return contact + about


def scrape_one_college(client: httpx.Client, college: sqlite3.Row, cfg: dict[str, Any]) -> dict[str, Any]:
    """Network only (runs in a worker thread); the main thread writes results.
    A malformed page (e.g. an href urllib cannot parse) fails only this college."""
    try:
        return _scrape_one_college(client, college, cfg)
    except Exception as exc:
        return {"college": college, "status": "failed", "phones": [], "pages": 0,
                "error": f"{type(exc).__name__}: {exc}"}


def _scrape_one_college(client: httpx.Client, college: sqlite3.Row, cfg: dict[str, Any]) -> dict[str, Any]:
    url = normalize_web_url(college["web_url"])
    if not url:
        return {"college": college, "status": "no_website", "phones": [], "pages": 0}
    timeout = float(cfg.get("timeout_seconds") or 20)
    html, code, final = fetch_html(client, url, timeout=timeout)
    if html is None or (code or 0) >= 400:
        html, code, final = fetch_html(client, _other_scheme(url), timeout=timeout)
    if html is None or (code or 0) >= 400:
        return {"college": college, "status": "failed", "phones": [], "pages": 0,
                "error": final if code is None else f"HTTP {code} {final}"}
    base = final or url

    phones: dict[str, dict] = {}

    def add_page(page_html: str, page_url: str) -> None:
        for rec in extract_phones(page_html):
            old = phones.get(rec["phone"])
            if old is None:
                phones[rec["phone"]] = {**rec, "source_url": page_url}
            elif rec["whatsapp"] and not old["whatsapp"]:
                old.update(whatsapp=1, type="mobile")

    add_page(html, base)
    pages, max_pages, misses = 1, int(cfg.get("max_pages_per_college") or 4), 0
    for page_url in contact_pages(html, base, cfg):
        if pages >= max_pages or misses >= 3:
            break
        if not same_registrable_host(base, page_url) or page_url.rstrip("/") == base.rstrip("/"):
            continue
        page_html, page_code, page_final = fetch_html(client, page_url, timeout=timeout)
        if page_html is None or (page_code or 0) >= 400:
            misses += 1
            continue
        pages += 1
        add_page(page_html, page_final or page_url)

    keep = sorted(phones.values(), key=lambda p: (_TYPE_ORDER.get(p["type"], 9), p["source"] != "tel_link"))
    keep = keep[: int(cfg.get("max_phones_per_college") or 10)]
    return {"college": college, "status": "found" if keep else "none", "phones": keep, "pages": pages}


def export_phones(conn: sqlite3.Connection, path: Path, phone_type: Optional[str]) -> int:
    rows = conn.execute(
        f"""
        SELECT p.aishe_code, p.college_name, c.district, c.state, c.web_url, p.phone, p.phone_type,
               p.is_whatsapp, p.phone_display, p.source, p.source_url, p.context, p.found_at
        FROM college_phones p JOIN colleges c ON c.aishe_code = p.aishe_code
        {"WHERE p.phone_type = ?" if phone_type else ""}
        ORDER BY c.state, c.district, p.college_name, p.phone_type
        """,
        [phone_type] if phone_type else [],
    ).fetchall()
    cols = ["aishe_code", "college_name", "district", "state", "website", "phone", "phone_type",
            "is_whatsapp", "phone_as_written", "source", "source_url", "context", "found_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def reclassify_phones(conn: sqlite3.Connection) -> dict[str, int]:
    """Re-label saved 6-8 numbers (not WhatsApp) with the India numbering plan."""
    changed: dict[str, int] = {}
    rows = conn.execute(
        "SELECT id, phone, phone_type FROM college_phones "
        "WHERE is_whatsapp = 0 AND phone_type IN ('mobile', 'landline')"
    ).fetchall()
    for row_id, phone, old_type in rows:
        national = phone[3:]
        if not national or national[0] not in "678":
            continue
        new_type = plan_type(national)
        if new_type and new_type != old_type:
            conn.execute("UPDATE college_phones SET phone_type = ? WHERE id = ?", (new_type, row_id))
            key = f"{old_type} -> {new_type}"
            changed[key] = changed.get(key, 0) + 1
    conn.commit()
    return changed


def export_colleges(conn: sqlite3.Connection, path: Path) -> int:
    """One row per college that has a number: Yes/No for mobile and landline + the numbers."""
    rows = conn.execute(
        """
        SELECT c.aishe_code, c.name, c.district, c.state, c.web_url, p.phone, p.phone_type, p.is_whatsapp
        FROM college_phones p JOIN colleges c ON c.aishe_code = p.aishe_code
        ORDER BY c.state, c.district, c.name, p.id
        """
    ).fetchall()
    colleges: dict[str, dict[str, Any]] = {}
    for code, name, district, state, web_url, phone, phone_type, is_whatsapp in rows:
        college = colleges.setdefault(code, {
            "info": [code, name, district, state, web_url],
            "mobile": [], "landline": [], "toll_free": [], "whatsapp": [],
        })
        college[phone_type].append(phone)
        if is_whatsapp:
            college["whatsapp"].append(phone)
    cols = ["aishe_code", "college_name", "district", "state", "website", "contact_type",
            "has_mobile", "has_landline", "mobile_count", "landline_count",
            "mobile_numbers", "landline_numbers", "toll_free_numbers", "whatsapp_numbers"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        for college in colleges.values():
            mobile, landline = college["mobile"], college["landline"]
            if mobile and landline:
                contact_type = "Mobile + Landline"
            elif mobile:
                contact_type = "Mobile only"
            elif landline:
                contact_type = "Landline only"
            else:
                contact_type = "Toll-free only"
            writer.writerow(college["info"] + [
                contact_type, "Yes" if mobile else "No", "Yes" if landline else "No",
                len(mobile), len(landline), "; ".join(mobile), "; ".join(landline),
                "; ".join(college["toll_free"]), "; ".join(college["whatsapp"]),
            ])
    return len(colleges)


def print_status(conn: sqlite3.Connection) -> None:
    print("College phone scrape stats:")
    for k, v in stats(conn).items():
        print(f"  {k:24} {v}")
    sample = conn.execute(
        "SELECT college_name, phone, phone_type, is_whatsapp FROM college_phones ORDER BY found_at DESC LIMIT 10"
    ).fetchall()
    if sample:
        print("\nRecent numbers:")
        for r in sample:
            wa = " (WhatsApp)" if r["is_whatsapp"] else ""
            print(f"  {r['phone']:15} {r['phone_type'] + wa:20} {r['college_name'][:50]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Scrape college phone numbers from college websites")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--config", type=Path, default=DEFAULT_SCRAPE_CONFIG)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None, help="Only these states")
    parser.add_argument("--district", nargs="+", default=None, help="Only these districts")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--retry-failed", action="store_true",
                        help="Re-queue colleges whose website could not be opened")
    parser.add_argument("--retry-none", action="store_true",
                        help="Re-queue colleges whose website had no phone number")
    parser.add_argument("--export", type=Path, default=None, help="Export numbers to CSV and exit")
    parser.add_argument("--type", choices=["mobile", "landline", "toll_free"], default=None,
                        help="With --export: only this phone type")
    parser.add_argument("--export-colleges", type=Path, default=None,
                        help="Export one row per college (mobile / landline Yes-No + numbers) and exit")
    parser.add_argument("--reclassify", action="store_true",
                        help="Re-label saved numbers starting 6-8 with the India numbering plan and exit")
    parser.add_argument("--terminal-refresh", type=int, default=None,
                        help="Clear the Terminal every N lines (0 = never; default from config)")
    args = parser.parse_args()

    conn = connect(resolve_project_path(args.db))
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        print(f"Exported {export_phones(conn, path, args.type)} rows -> {path}")
        return 0
    if args.reclassify:
        for change, count in reclassify_phones(conn).items():
            print(f"  {change}: {count}")
        print_status(conn)
        return 0
    if args.export_colleges:
        path = resolve_project_path(args.export_colleges)
        print(f"Exported {export_colleges(conn, path)} colleges -> {path}")
        return 0

    cfg = load_scrape_config(resolve_project_path(args.config))
    terminal_refresh = args.terminal_refresh if args.terminal_refresh is not None \
        else int(cfg.get("terminal_refresh", 500))
    progress_state: dict[str, Any] = {"done": 0, "total": 0}
    logger = setup_logging(terminal_refresh, progress_state)
    added = import_colleges(conn, SOURCE_COLLEGES_DB)
    if added:
        logger.info("Imported %s colleges from %s", added, SOURCE_COLLEGES_DB)
    if args.retry_failed:
        logger.info("Re-queued %s colleges whose website failed", requeue_status(conn, ["failed"]))
    if args.retry_none:
        logger.info("Re-queued %s colleges with no number", requeue_status(conn, ["none"]))
    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 8)
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_state["total"] = target
    progress_every = int(cfg.get("progress_every") or 100)
    logger.info("Pages per college: up to %s | workers %s | terminal cleared every %s lines",
                cfg.get("max_pages_per_college") or 4, workers, terminal_refresh or "never")
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones("College phone scrape", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }
    done = found = mobiles = landlines = 0
    started = time.time()

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: College phone scrape",
            f"This run: {target} | ntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )
    with httpx.Client(headers=headers, verify=False, http2=False) as client, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        while not limit or done < limit:
            take = workers * 4 if not limit else min(workers * 4, limit - done)
            batch = claim_colleges(conn, take, args.state, args.district)
            if not batch:
                logger.info("No pending colleges left for this filter.")
                break
            for res in pool.map(lambda c: scrape_one_college(client, c, cfg), batch):
                college, phones = res["college"], res["phones"]
                done += 1
                progress_state["done"] = done
                serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                if phones:
                    save_phones(conn, college["aishe_code"], college["name"], phones)
                    found += 1
                    mobiles += sum(p["type"] == "mobile" for p in phones)
                    landlines += sum(p["type"] == "landline" for p in phones)
                    logger.info("%s FOUND  %-50s -> %s", serial, college["name"][:50],
                                ", ".join(f"{p['phone']} {p['type']}{' WA' if p['whatsapp'] else ''}"
                                          for p in phones[:4]) + (" ..." if len(phones) > 4 else ""))
                elif res["status"] == "failed":
                    logger.info("%s failed %-50s (%s)", serial, college["name"][:50], (res.get("error") or "")[:80])
                else:
                    logger.info("%s %-6s %-50s (%s pages)", serial, res["status"][:6], college["name"][:50],
                                res["pages"])
                finish_college(conn, college["aishe_code"], res["status"], len(phones), res["pages"],
                               res.get("error"))
                milestones.update(done, target, extra=f"Colleges with a phone number this run: {found}")
                if done % progress_every == 0:
                    rate = done / max((time.time() - started) / 3600, 1e-6)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"College phone scrape: {done}/{target}",
                            f"Progress: {done}/{target} | found {found}",
                            tags="chart_with_upwards_trend",
                        )
                    logger.info(
                        "Progress: %s/%s (%.1f%%) | found %s (%.0f%%) | %s mobile, %s landline | "
                        "%.0f colleges/hour | ~%.1f h left",
                        done, target, 100 * done / max(target, 1), found, 100 * found / done,
                        mobiles, landlines, rate, (target - done) / rate if rate else 0,
                    )

    summary = stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s colleges, %s with a number (%s mobile, %s landline)",
                done, found, mobiles, landlines)
    for key, value in summary.items():
        logger.info("  %-24s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    if done:
        send_notification(
            f"College phone scrape finished: {found} colleges with numbers from {done}",
            f"This run: {done}/{target} colleges in {(time.time() - started) / 3600:.1f} h, "
            f"{found} with a phone number ({mobiles} mobile, {landlines} landline).\n\n"
            + "\n".join(f"{k}: {v}" for k, v in summary.items()),
            log=logger.info,
        )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: College phone scrape",
            f"searched {done}, found {found}",
            tags="white_check_mark",
        )

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("College phone scrape stopped with an error", f"{type(exc).__name__}: {exc}")
        raise
