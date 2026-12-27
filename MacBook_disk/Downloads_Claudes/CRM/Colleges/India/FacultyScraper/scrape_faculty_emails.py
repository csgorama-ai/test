"""Scrape college websites for faculty member email addresses.

Reads colleges imported from AISHE (see import_colleges.py), crawls each
college homepage + faculty/staff/contact pages, extracts person-looking emails,
and stores them in data/faculty_emails.db with resume support.

Layout / batch / logging patterns follow IASGovt and Scrape_aishe.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

import ctypes
if sys.platform == "win32":
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        mode.value &= ~0x0040
        kernel32.SetConsoleMode(handle, mode)
    except Exception:
        pass

import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
import project_paths  # noqa: F401 — puts project root on sys.path

from email_extract import (
    classify_page,
    extract_emails_from_html,
    extract_links,
    is_allowed_contact_email,
    normalize_web_url,
    prioritize_urls,
)
from faculty_db import (
    claim_next_college,
    connect,
    mark_done,
    mark_failed,
    mark_skipped,
    peek_next_colleges,
    requeue_zero_email_colleges,
    reset_failed,
    save_emails,
    save_visited_page,
    stats,
)
from project_paths import (
    DEFAULT_SCRAPE_CONFIG,
    LOGS_DIR,
    SCRAPE_CONFIG_EXAMPLE,
    ensure_dirs,
    resolve_db_path,
    resolve_project_path,
)

USER_AGENT = (
    "Mozilla/5.0 (compatible; CRM/CollegesResearchBot/1.0; "
    "+https://local.research; academic contact discovery)"
)

PROBE_PATHS = (
    "/faculty",
    "/faculty/",
    "/staff",
    "/staff/",
    "/people",
    "/directory",
    "/contact",
    "/contact-us",
    "/contactus",
    "/contact.php",
    "/contact-us.php",
    "/contact.html",
    "/about",
    "/about-us",
    "/academics",
    "/departments",
    "/department",
    "/our-faculty",
    "/faculty-members",
    "/teachers",
    "/placement",
    "/placements",
    "/placement-cell",
    "/training-placement",
    "/tnp",
    "/admission",
    "/admissions",
    "/iqac",
    "/iqac/contact",
)

SUMMARY_WIDTH = 62


def human_pause(base: float, jitter: float = 0.0) -> float:
    """Sleep a randomized duration around base (±jitter), floored at 0."""
    if base <= 0 and jitter <= 0:
        return 0.0
    lo = max(0.0, base - jitter)
    hi = max(lo, base + jitter)
    seconds = random.uniform(lo, hi)
    if seconds > 0:
        time.sleep(seconds)
    return seconds


def play_system_beep() -> None:
    """Short system beep (no speech)."""
    import subprocess

    try:
        if sys.platform == "win32":
            import winsound

            winsound.Beep(1000, 120)
        elif sys.platform == "darwin":
            subprocess.Popen(
                ["osascript", "-e", "beep"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()
    except Exception:
        pass


def play_progress_audio(colleges_in_cycle: int) -> None:
    """Audible cue: beep, then speak script name and colleges processed in this cycle."""
    import subprocess

    msg = f"Faculty Scraper, {colleges_in_cycle} colleges processed"
    if sys.platform == "win32":
        try:
            import winsound

            winsound.Beep(880, 180)
            winsound.Beep(1175, 220)
        except Exception:
            pass
        try:
            safe = msg.replace("'", "''")
            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Add-Type -AssemblyName System.Speech; "
                    f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return

    # macOS / Linux
    try:
        subprocess.Popen(
            ["say", msg] if sys.platform == "darwin" else ["espeak", msg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def start_prevent_sleep():
    """Keep Mac awake while scraping (no keyboard/mouse needed)."""
    import subprocess

    if sys.platform != "darwin":
        return None
    try:
        # -d display, -i idle, -m disk, -s system (on AC); -w exits when this PID ends
        return subprocess.Popen(
            ["caffeinate", "-dims", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None


def stop_prevent_sleep(proc) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


def _row_to_college(row) -> dict[str, Any]:
    return {
        "aishe_code": row["aishe_code"],
        "name": row["name"],
        "state": row["state"],
        "district": row["district"],
        "web_url": row["web_url"],
        "college_type": row["college_type"],
        "university_name": row["university_name"],
    }


def _process_college_job(
    college: dict[str, Any],
    *,
    db_path: Path,
    headers: dict[str, str],
    max_pages: int,
    delay: float,
    delay_jitter: float,
    person_only: bool,
    timeout: float,
    dry_run: bool,
    max_emails: int | None,
    college_deadline_seconds: float = 90.0,
    use_browser: bool = True,
    use_wayback: bool = True,
) -> dict[str, Any]:
    """Worker: scrape one claimed college with its own DB + HTTP client."""
    logger = logging.getLogger("faculty_scrape")
    code = college["aishe_code"]
    name = (college.get("name") or "")[:70]
    conn = connect(db_path)
    try:
        with httpx.Client(headers=headers, verify=False, http2=False) as client:
            pages, email_dicts = scrape_one_college(
                client,
                conn,
                college,
                max_pages=max_pages,
                delay=delay,
                delay_jitter=delay_jitter,
                person_only=person_only,
                timeout=timeout,
                dry_run=dry_run,
                max_emails=max_emails,
                college_deadline_seconds=college_deadline_seconds,
                use_browser=use_browser,
                use_wayback=use_wayback,
            )
        logger.info("[%s] %s | pages=%s emails=%s", code, name, pages, len(email_dicts))
        return {
            "ok": True,
            "aishe_code": code,
            "college_name": college.get("name"),
            "pages": pages,
            "emails": email_dicts,
            "error": None,
        }
    except Exception as exc:
        if not dry_run:
            mark_failed(conn, code, str(exc))
        if "Site down or unreachable" in str(exc):
            logger.error("[%s] FAILED: %s", code, exc)
        else:
            logger.exception("[%s] FAILED: %s", code, exc)
        return {
            "ok": False,
            "aishe_code": code,
            "college_name": college.get("name"),
            "pages": 0,
            "emails": [],
            "error": str(exc),
        }
    finally:
        conn.close()


def setup_logging(progress=None) -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"scrape_{stamp}.log"
    logger = logging.getLogger("faculty_scrape")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    if progress is not None:
        try:
            sys.path.insert(
                0,
                str(Path(__file__).resolve().parents[3] / "python_scripts"),
            )
            from console_progress import ConsoleProgressLogHandler

            stream_handler = ConsoleProgressLogHandler(progress)
        except Exception:
            stream_handler = logging.StreamHandler(sys.stdout)
            stream_handler.setFormatter(fmt)
    else:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(fmt)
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


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        if SCRAPE_CONFIG_EXAMPLE.is_file():
            path.write_text(SCRAPE_CONFIG_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            return {}
    return json.loads(path.read_text(encoding="utf-8"))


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


def fetch_html_wayback(
    client: httpx.Client,
    url: str,
    *,
    timeout: float = 20.0,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    """Fall back to Internet Archive closest snapshot when the live site is down."""
    try:
        api = "https://archive.org/wayback/available"
        meta = client.get(api, params={"url": url}, timeout=min(15.0, timeout))
        if meta.status_code >= 400:
            return None, meta.status_code, f"wayback_api_http_{meta.status_code}"
        data = meta.json() if meta.text else {}
        closest = ((data.get("archived_snapshots") or {}).get("closest") or {})
        snap = (closest.get("url") or "").strip()
        if not snap or not closest.get("available"):
            return None, None, "wayback_no_snapshot"
        return fetch_html(client, snap, timeout=timeout)
    except Exception as exc:
        return None, None, f"wayback_{type(exc).__name__}: {exc}"


_POPUP_CLOSE_SELECTORS = (
    'button[aria-label="Close"]',
    'button[aria-label="close"]',
    '[aria-label="Close"]',
    ".close",
    "button.close",
    ".popup-close",
    ".modal-close",
    "#close",
    "button:has-text('Close')",
    "button:has-text('×')",
    "button:has-text('Accept')",
    "button:has-text('I Agree')",
    "button:has-text('Agree')",
    "button:has-text('OK')",
    ".cookie-accept",
    "#cookie-accept",
)


def fetch_html_browser(
    url: str,
    *,
    timeout: float = 25.0,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    """Fetch with Chromium; dismiss common popups/overlays (bot walls, modals)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None, None, "playwright_not_installed"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent=USER_AGENT)
            page = context.new_page()
            page.set_default_timeout(int(timeout * 1000))
            page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 1000))
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
            for sel in _POPUP_CLOSE_SELECTORS:
                try:
                    loc = page.locator(sel).first
                    if loc.count() > 0 and loc.is_visible():
                        loc.click(timeout=800)
                        page.wait_for_timeout(200)
                except Exception:
                    continue
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
            page.wait_for_timeout(400)
            html = page.content()
            final = page.url
            browser.close()
            if len(html) > 400_000:
                html = html[:400_000]
            return html, 200, final
    except Exception as exc:
        return None, None, f"browser_{type(exc).__name__}: {exc}"


def fetch_html_resilient(
    client: httpx.Client,
    url: str,
    *,
    timeout: float = 20.0,
    use_browser: bool = True,
    use_wayback: bool = True,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    """Live httpx → optional browser (popup dismiss) → optional Wayback Machine."""
    html, status, final = fetch_html(client, url, timeout=timeout)
    if html:
        return html, status, final

    live_err = final
    if use_browser:
        b_html, b_status, b_final = fetch_html_browser(url, timeout=max(timeout, 20.0))
        if b_html:
            return b_html, b_status, b_final
        live_err = f"{live_err}; browser={b_final}"

    if use_wayback:
        w_html, w_status, w_final = fetch_html_wayback(client, url, timeout=timeout)
        if w_html:
            return w_html, w_status, w_final
        live_err = f"{live_err}; wayback={w_final}"

    return None, status, live_err


def build_seed_urls(base_url: str) -> list[str]:
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    seeds = [base_url.rstrip("/") + "/", origin + "/"]
    for path in PROBE_PATHS:
        seeds.append(origin + path)
    return list(dict.fromkeys(seeds))


def scrape_one_college(
    client: httpx.Client,
    conn,
    college,
    *,
    max_pages: int,
    delay: float,
    person_only: bool,
    timeout: float,
    dry_run: bool = False,
    max_emails: int | None = None,
    delay_jitter: float = 0.0,
    college_deadline_seconds: float = 90.0,
    use_browser: bool = True,
    use_wayback: bool = True,
) -> tuple[int, list[dict]]:
    """Crawl one college. Returns (pages_visited, email dicts).

    dry_run: do not write queue/emails/visited rows.
    max_emails: stop early once this many unique emails are collected.
    """
    logger = logging.getLogger("faculty_scrape")
    raw_url = college["web_url"]
    base = normalize_web_url(raw_url)
    if not base:
        if not dry_run:
            mark_skipped(conn, college["aishe_code"], "invalid web_url")
        return 0, []

    # Do not scrape social media or generic blog domains
    domain = urlparse(base).netloc.lower()
    skip_domains = [
        'facebook.com', 'instagram.com', 'twitter.com', 'linkedin.com', 
        'youtube.com', 'x.com', 'blogspot.com', 'wordpress.com', 'wa.me'
    ]
    if any(domain == d or domain.endswith('.' + d) for d in skip_domains):
        if not dry_run:
            mark_skipped(conn, college["aishe_code"], f"Skipped social media/blog domain: {domain}")
        return 0, []

    aishe = college["aishe_code"]
    logger.info(
        "START %s | %s | %s",
        aishe,
        (college.get("name") or "")[:60],
        college.get("web_url"),
    )
    t0 = time.monotonic()
    queue: list[str] = build_seed_urls(base)
    visited: set[str] = set()
    all_emails: list[dict] = []
    seen_emails: set[str] = set()
    pages_ok = 0
    first_error = None

    while queue and len(visited) < max_pages:
        if college_deadline_seconds > 0 and (time.monotonic() - t0) > college_deadline_seconds:
            logger.warning(
                "TIMEOUT %s after %.0fs (%s links tried) — moving on",
                aishe,
                time.monotonic() - t0,
                len(visited),
            )
            break
        if max_emails is not None and len(seen_emails) >= max_emails:
            break

        url = queue.pop(0)
        key = url.rstrip("/").lower()
        if key in visited:
            continue
        visited.add(key)

        if len(visited) == 1 or len(visited) % 3 == 0:
            logger.info(
                "  %s ... tried %s links (loaded %s pages, %.0fs)",
                aishe,
                len(visited),
                pages_ok,
                time.monotonic() - t0,
            )

        html, status, final = fetch_html_resilient(
            client,
            url,
            timeout=timeout,
            use_browser=use_browser,
            use_wayback=use_wayback,
        )
        page_kind = classify_page(url)

        if html is None:
            if status is None and not first_error:
                first_error = final
                if pages_ok == 0:
                    # Site is completely down, don't bother trying the remaining probe paths
                    break
            if not dry_run:
                save_visited_page(
                    conn,
                    aishe,
                    url,
                    status_code=status,
                    page_kind=page_kind,
                    emails_on_page=0,
                )
            human_pause(delay, delay_jitter)
            continue

        final_url = final if final and final.startswith("http") else url
        emails = extract_emails_from_html(
            html,
            final_url,
            page_kind=page_kind,
            person_only=person_only,
        )
        email_dicts = []
        for e in emails:
            if e.email in seen_emails:
                continue
            # Only college/edu, gmail/yahoo, or this college's own domain.
            if not is_allowed_contact_email(e.email, site_host=domain):
                continue
            if max_emails is not None and len(seen_emails) >= max_emails:
                break
            item = {
                "email": e.email,
                "name": e.name,
                "designation": e.designation,
                "department": e.department,
                "source_url": e.source_url,
                "page_kind": e.page_kind,
            }
            email_dicts.append(item)
            seen_emails.add(e.email)
            all_emails.append(item)

        if not dry_run:
            save_emails(conn, aishe, email_dicts)
            save_visited_page(
                conn,
                aishe,
                final_url,
                status_code=status,
                page_kind=page_kind,
                emails_on_page=len(email_dicts),
            )
        pages_ok += 1

        # Cap HTML for link extraction too (same hang risk as email regex)
        link_html = html if len(html) <= 150_000 else html[:150_000]
        links = extract_links(link_html, final_url)
        for nxt in prioritize_urls(links.faculty_urls, limit=20):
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

        human_pause(delay, delay_jitter)

    if pages_ok == 0 and first_error:
        raise Exception(f"Site down or unreachable: {first_error}")

    if not dry_run:
        mark_done(
            conn,
            aishe,
            pages_visited=len(visited),
            emails_found=len(seen_emails),
        )
    return len(visited), all_emails


def export_csv(conn, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT c.aishe_code, c.name AS college_name, c.state, c.district,
               c.web_url, f.email, f.name AS faculty_name, f.designation,
               f.department, f.source_url, f.page_kind, f.found_at
        FROM faculty_emails f
        JOIN colleges c ON c.aishe_code = f.aishe_code
        ORDER BY c.state, c.name, f.email
        """
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "aishe_code",
                "college_name",
                "state",
                "district",
                "web_url",
                "email",
                "faculty_name",
                "designation",
                "department",
                "source_url",
                "page_kind",
                "found_at",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["aishe_code"],
                    r["college_name"],
                    r["state"],
                    r["district"],
                    r["web_url"],
                    r["email"],
                    r["faculty_name"],
                    r["designation"],
                    r["department"],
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
        SELECT email, name, source_url FROM faculty_emails
        ORDER BY id DESC LIMIT 10
        """
    ).fetchall()
    if sample:
        print("\nRecent emails:")
        for r in sample:
            print(f"  {r['email']:40}  {r['name'] or '-':25}  {r['source_url']}")


def main() -> int:
    ensure_dirs()
    cfg = load_config(DEFAULT_SCRAPE_CONFIG)

    parser = argparse.ArgumentParser(
        description="Scrape faculty emails from college websites"
    )
    parser.add_argument("--db", type=Path, default=None, help="SQLite DB path")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_SCRAPE_CONFIG,
        help="scrape_config.json path",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Colleges this run (default: config.batch; 0 = all pending)",
    )
    parser.add_argument("--max-pages", type=int, default=None)
    parser.add_argument("--delay", type=float, default=None)
    parser.add_argument("--state", type=str, default=None)
    parser.add_argument(
        "--include-generic",
        action="store_true",
        help="Also keep generic role emails (info@, principal@, ...)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Peek pending colleges; print emails; write nothing to DB/queue",
    )
    parser.add_argument(
        "--max-emails",
        type=int,
        default=None,
        help="Stop after collecting this many emails (useful with --dry-run)",
    )
    parser.add_argument("--list", action="store_true", help="Show DB stats and exit")
    parser.add_argument("--status", action="store_true", help="Alias for --list")
    parser.add_argument(
        "--reset-failed",
        action="store_true",
        help="Re-queue failed/running colleges and exit",
    )
    parser.add_argument(
        "--requeue-zero-emails",
        action="store_true",
        help=(
            "Re-queue done/failed/skipped colleges that still have zero emails, then exit"
        ),
    )
    parser.add_argument(
        "--requeue-misses",
        action="store_true",
        help=(
            "Re-queue failed/running PLUS done/skipped with zero emails "
            "(~17.5k failed + ~12.9k empty), then exit"
        ),
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Disable Playwright fallback (popup dismiss / JS pages)",
    )
    parser.add_argument(
        "--no-wayback",
        action="store_true",
        help="Disable Internet Archive fallback when live site is down",
    )
    parser.add_argument(
        "--export",
        type=Path,
        default=None,
        help="Export all found emails to CSV and exit",
    )
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel college workers (default: config.max_workers)",
    )
    args = parser.parse_args()

    if args.config != DEFAULT_SCRAPE_CONFIG:
        cfg = load_config(resolve_project_path(args.config))

    db_path = resolve_db_path(args.db or cfg.get("db_path"))
    max_pages = args.max_pages if args.max_pages is not None else int(cfg.get("max_pages") or 12)
    delay = args.delay if args.delay is not None else float(cfg.get("delay_seconds") or 1.0)
    delay_jitter = float(cfg.get("delay_jitter_seconds") or 0.0)
    college_pause = float(cfg.get("college_pause_seconds") or 0.0)
    college_pause_jitter = float(cfg.get("college_pause_jitter_seconds") or 0.0)
    timeout = args.timeout if args.timeout is not None else float(cfg.get("timeout_seconds") or 20.0)
    workers = args.workers if args.workers is not None else int(cfg.get("max_workers") or 1)
    workers = max(1, workers)
    college_deadline = float(cfg.get("college_deadline_seconds") or 90.0)
    state = args.state if args.state is not None else cfg.get("state")
    if state == "":
        state = None
    person_only = not (args.include_generic or cfg.get("include_generic"))
    use_browser = not args.no_browser and bool(cfg.get("use_browser", True))
    use_wayback = not args.no_wayback and bool(cfg.get("use_wayback", True))
    max_emails = args.max_emails
    if max_emails is None and cfg.get("max_emails") is not None:
        max_emails = int(cfg["max_emails"])

    if args.limit is not None:
        limit = args.limit
    elif args.dry_run and max_emails is not None:
        limit = int(cfg.get("dry_run_batch") or cfg.get("batch") or 50)
    else:
        limit = int(cfg.get("batch") or 0)
    unlimited = limit <= 0
    conn = connect(db_path)

    if args.list or args.status:
        print_status(conn)
        conn.close()
        return 0

    if args.reset_failed:
        n = reset_failed(conn)
        print(f"Re-queued {n} failed/stuck colleges")
        conn.close()
        return 0

    if args.requeue_zero_emails:
        n = requeue_zero_email_colleges(conn)
        print(f"Re-queued {n} colleges with zero emails for another pass")
        conn.close()
        return 0

    if args.requeue_misses:
        n_fail = reset_failed(conn)
        n_zero = requeue_zero_email_colleges(conn)
        print(f"Re-queued failed/stuck: {n_fail}")
        print(f"Re-queued zero-email done/skipped: {n_zero}")
        print(f"Pending now: {stats(conn).get('queue_pending', '?')}")
        conn.close()
        return 0

    if args.export:
        out = resolve_project_path(args.export)
        n = export_csv(conn, out)
        print(f"Exported {n} emails -> {out}")
        conn.close()
        return 0

    s = stats(conn)
    if s.get("colleges", 0) == 0:
        print("No colleges in DB. Run first:")
        print("  python import_colleges.py")
        print("  batch/import_colleges.sh")
        conn.close()
        return 1

    # 0 / unset batch = drain all pending (overnight-safe); optional --limit still caps a run
    if unlimited:
        if state:
            limit = conn.execute(
                """
                SELECT COUNT(*) FROM scrape_queue q
                JOIN colleges c ON c.aishe_code = q.aishe_code
                WHERE q.status = 'pending'
                  AND c.web_url IS NOT NULL AND TRIM(c.web_url) != ''
                  AND c.state = ?
                """,
                (state,),
            ).fetchone()[0]
        else:
            limit = int(s.get("queue_pending") or 0)
        if limit <= 0:
            print("No pending colleges to scrape.")
            conn.close()
            return 0

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "python_scripts"))
        from console_progress import ConsoleProgress

        progress = ConsoleProgress(limit, label="Faculty Scraper")
    except Exception:
        progress = None

    logger = setup_logging(progress)
    caffeinate_proc = start_prevent_sleep()
    if caffeinate_proc is not None:
        logger.info("macOS sleep prevention active (caffeinate -dims -w %s)", os.getpid())

    log_summary(
        logger,
        title="overall database status (start)",
        cumulative={
            "Colleges": s.get("colleges", 0),
            "Emails": s.get("emails", 0),
            "Queue pending": s.get("queue_pending", 0),
            "Queue done": s.get("queue_done", 0),
            "Queue failed": s.get("queue_failed", 0),
            "Queue skipped": s.get("queue_skipped", 0),
        },
        footer=f"DB: {db_path}",
    )

    mode = "DRY-RUN" if args.dry_run else "scrape"
    logger.info(
        "Starting %s | pending=%s emails=%s limit=%s max_pages=%s "
        "delay=%s±%ss college_pause=%s±%ss workers=%s timeout=%ss "
        "college_deadline=%ss max_emails=%s state=%s",
        mode,
        s.get("queue_pending", 0),
        s.get("emails", 0),
        "all-pending" if unlimited else limit,
        max_pages,
        delay,
        delay_jitter,
        college_pause,
        college_pause_jitter,
        workers,
        timeout,
        college_deadline,
        max_emails if max_emails is not None else "none",
        state or "ALL",
    )

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }

    done = 0
    total_emails = 0
    failed = 0
    collected: list[dict] = []
    peek_offset = 0

    try:
        while done < limit:
            if max_emails is not None and total_emails >= max_emails:
                break

            claim_n = min(workers, limit - done)
            if args.dry_run:
                batch_rows = peek_next_colleges(
                    conn, state=state, limit=claim_n, offset=peek_offset
                )
                peek_offset += len(batch_rows)
            else:
                batch_rows = claim_next_college(conn, state=state, limit=claim_n)

            if not batch_rows:
                logger.info("No more pending colleges.")
                break

            colleges = [_row_to_college(r) for r in batch_rows]
            remaining = None
            if max_emails is not None:
                remaining = max(0, max_emails - total_emails)

            # Soft deadline inside scrape_one_college (stop adding pages).
            # Hard wait is softer still (+60s) so a slow-but-working college is not
            # aborted mid-scrape; only truly stuck workers are abandoned.
            hard_timeout = max(120.0, college_deadline + 60.0)
            job_kwargs = dict(
                db_path=db_path,
                headers=headers,
                max_pages=max_pages,
                delay=delay,
                delay_jitter=delay_jitter,
                person_only=person_only,
                timeout=timeout,
                dry_run=args.dry_run,
                max_emails=remaining,
                college_deadline_seconds=college_deadline,
                use_browser=use_browser,
                use_wayback=use_wayback,
            )

            results: list[dict] = []
            pool = ThreadPoolExecutor(max_workers=min(workers, len(colleges)))
            try:
                fut_to_college = {
                    pool.submit(_process_college_job, college, **job_kwargs): college
                    for college in colleges
                }
                pending_futs = set(fut_to_college)
                started_at = {fut: time.monotonic() for fut in pending_futs}

                while pending_futs:
                    finished, _ = wait(
                        pending_futs, timeout=2.0, return_when=FIRST_COMPLETED
                    )
                    now = time.monotonic()

                    for fut in list(finished):
                        pending_futs.discard(fut)
                        college = fut_to_college[fut]
                        try:
                            results.append(fut.result(timeout=0))
                        except Exception as exc:
                            code = college["aishe_code"]
                            if not args.dry_run:
                                mark_failed(conn, code, str(exc))
                            logger.error("[%s] FAILED: %s", code, exc)
                            results.append(
                                {
                                    "ok": False,
                                    "aishe_code": code,
                                    "college_name": college.get("name"),
                                    "pages": 0,
                                    "emails": [],
                                    "error": str(exc),
                                }
                            )

                    # Hard timeout: abandon workers that exceeded deadline
                    for fut in list(pending_futs):
                        elapsed = now - started_at[fut]
                        if elapsed < hard_timeout:
                            continue
                        college = fut_to_college[fut]
                        code = college["aishe_code"]
                        logger.warning(
                            "HARD TIMEOUT %s after %.0fs (limit %.0fs) — skipping college",
                            code,
                            elapsed,
                            hard_timeout,
                        )
                        if not args.dry_run:
                            mark_failed(
                                conn,
                                code,
                                f"hard timeout after {hard_timeout:.0f}s",
                            )
                        results.append(
                            {
                                "ok": False,
                                "aishe_code": code,
                                "college_name": college.get("name"),
                                "pages": 0,
                                "emails": [],
                                "error": f"hard timeout after {hard_timeout:.0f}s",
                            }
                        )
                        pending_futs.discard(fut)
            finally:
                # Do not wait forever for abandoned hung threads
                pool.shutdown(wait=False, cancel_futures=True)

            for result in results:
                done += 1
                if result["ok"]:
                    n_found = len(result["emails"])
                    total_emails += n_found
                    for item in result["emails"]:
                        collected.append(
                            {
                                **item,
                                "aishe_code": result["aishe_code"],
                                "college_name": result.get("college_name"),
                            }
                        )
                        logger.info(
                            "  EMAIL: %s | name=%s | source=%s",
                            item["email"],
                            item.get("name") or "-",
                            item.get("source_url"),
                        )
                else:
                    failed += 1

                if progress is not None:
                    progress.record_done()
                elif done % 20 == 0 and done < limit:
                    play_system_beep()

            if college_pause > 0 or college_pause_jitter > 0:
                paused = human_pause(college_pause, college_pause_jitter)
                if paused > 0:
                    logger.info("  [Pause] %.1fs before next worker batch", paused)
    finally:
        stop_prevent_sleep(caffeinate_proc)

    if args.dry_run:
        logger.info("")
        logger.info("DRY-RUN complete — nothing written to DB/queue")
        if collected:
            first = collected[0]
            logger.info(
                "First email: %s (college=%s, source=%s)",
                first["email"],
                first.get("aishe_code"),
                first.get("source_url"),
            )
        else:
            logger.info("No emails found in this dry-run window.")
        log_summary(
            logger,
            title="faculty website scrape (dry-run)",
            current={
                "Colleges peeked": done,
                "Emails found": total_emails,
                "Failed": failed,
                "Persisted": "no",
            },
            cumulative={
                "Colleges": s.get("colleges", 0),
                "Emails (unchanged)": s.get("emails", 0),
                "Queue pending (unchanged)": s.get("queue_pending", 0),
            },
            footer=f"DB: {db_path} (not modified)",
        )
        conn.close()
        return 0 if total_emails > 0 else 2

    final = stats(conn)
    log_summary(
        logger,
        title="faculty website scrape",
        current={
            "Colleges processed": done,
            "Emails found": total_emails,
            "Failed": failed,
        },
        cumulative={
            "Colleges": final.get("colleges", 0),
            "Emails": final.get("emails", 0),
            "Queue pending": final.get("queue_pending", 0),
            "Queue done": final.get("queue_done", 0),
            "Queue failed": final.get("queue_failed", 0),
            "Queue skipped": final.get("queue_skipped", 0),
        },
        footer=f"DB: {db_path}",
    )
    conn.close()
    
    print("\n[Finished] Run complete (queue empty or limit reached).")
    return 0


if __name__ == "__main__":
    try:
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except Exception:
        pass
    sys.exit(main())
