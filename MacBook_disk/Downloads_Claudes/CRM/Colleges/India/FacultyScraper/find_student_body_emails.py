"""Find student-body / cell emails for Indian colleges (AISHE list).

Per college: optional site crawl (probe paths + role link hints), then
Jobs/multi_search.py queries for Student Council, Students' Union, SAC,
E-Cell, and Placement Cell. Keeps role mailboxes (placement@, ecell@, …)
and person-looking emails from matching pages.

    python3 find_student_body_emails.py
    python3 find_student_body_emails.py --state Karnataka --limit 100
    python3 find_student_body_emails.py --status
    python3 find_student_body_emails.py --export output/student_body_emails.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import sqlite3
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import httpx

import project_paths  # noqa: F401 — puts project root on sys.path

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

from email_extract import (
    extract_emails_from_html,
    extract_links,
    is_allowed_contact_email,
    is_ignored_email,
    normalize_web_url,
    same_registrable_host,
)
from faculty_db import connect
from find_college_instagram import clean_college_name
from project_paths import CONFIG_DIR, LOGS_DIR, ensure_dirs, resolve_db_path, resolve_project_path
from student_body_db import (
    claim_colleges,
    count_pending,
    finish_college,
    init_student_body_schema,
    requeue_college,
    requeue_empty,
    save_emails,
    student_body_stats,
)

_JOBS_DIR = Path(__file__).resolve().parents[4] / "Jobs"
if str(_JOBS_DIR) not in sys.path:
    sys.path.insert(0, str(_JOBS_DIR))
import multi_search  # noqa: E402
from email_notify import Milestones, send_notification  # noqa: E402
from multi_search import SearchBlocked  # noqa: E402

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

DEFAULT_CONFIG = CONFIG_DIR / "student_body_config.json"
SUMMARY_WIDTH = 62
USER_AGENT = (
    "Mozilla/5.0 (compatible; CRM/CollegesResearchBot/1.0; "
    "+https://local.research; academic contact discovery)"
)

# Prefer role-looking locals when tagging / ranking
_ROLE_LOCAL_HINTS = {
    "student_council": ("council", "studcouncil", "studentscouncil", "sc"),
    "students_union": ("union", "gymkhana", "su"),
    "sac": ("sac", "studentaffairs", "affairs"),
    "e_cell": ("ecell", "e-cell", "edcell", "entrepreneur", "startup", "incubat"),
    "placement_cell": (
        "placement", "placements", "tpo", "tnp", "trainingplacement",
        "career", "careers", "cdc",
    ),
}


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class _ElapsedFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        secs = int(record.relativeCreated / 1000)
        record.elapsed = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        return super().format(record)


def setup_logging() -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"student_body_{stamp}.log"
    logger = logging.getLogger("student_body")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def site_host(web_url: str) -> str:
    url = normalize_web_url(web_url)
    if not url:
        return ""
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host or " " in host:
        return ""
    return host


def fetch_html(url: str, timeout: float) -> str:
    try:
        with httpx.Client(
            headers={"User-Agent": USER_AGENT},
            verify=False,
            follow_redirects=True,
            timeout=timeout,
        ) as client:
            resp = client.get(url)
        ctype = (resp.headers.get("content-type") or "").lower()
        if resp.status_code >= 400 or ("html" not in ctype and "text/" not in ctype and ctype):
            return ""
        return resp.text[:400_000]
    except Exception:
        return ""


def role_for_email(email: str, default: str = "other") -> str:
    local = email.split("@", 1)[0].lower()
    for tag, hints in _ROLE_LOCAL_HINTS.items():
        if any(h in local for h in hints):
            return tag
    return default


def role_for_url_or_text(blob: str, roles: list[dict[str, Any]]) -> str:
    low = (blob or "").lower()
    for role in roles:
        hints = [h.lower() for h in (role.get("local_hints") or [])]
        phrases = [p.lower() for p in (role.get("phrases") or [])]
        if any(h and h in low for h in hints) or any(p and p in low for p in phrases):
            return role["tag"]
    return "other"


def keep_email(email: str, host: str) -> bool:
    if not email or "@" not in email or is_ignored_email(email):
        return False
    return is_allowed_contact_email(email, host or None)


def collect_from_html(
    html: str,
    url: str,
    host: str,
    role_hint: str,
    search_query: str,
    result_title: str,
    found: dict[tuple[str, str], dict[str, Any]],
) -> None:
    for item in extract_emails_from_html(html, url, page_kind="student_body", person_only=False):
        email = (item.email or "").strip().lower()
        if not keep_email(email, host):
            continue
        tag = role_for_email(email, role_hint)
        if tag == "other" and role_hint != "other":
            tag = role_hint
        elif tag == "other" and result_title:
            tag = role_for_email(email, "other")
        key = (email, tag)
        found.setdefault(
            key,
            {
                "email": email,
                "role_tag": tag,
                "source_url": url,
                "search_query": search_query,
                "result_title": result_title,
            },
        )


def crawl_college_site(
    base_url: str,
    host: str,
    cfg: dict[str, Any],
    roles: list[dict[str, Any]],
    found: dict[tuple[str, str], dict[str, Any]],
) -> int:
    """Probe known paths + follow on-site links whose URL matches role hints."""
    timeout = float(cfg.get("fetch_timeout") or 12)
    pages = 0
    base = normalize_web_url(base_url) or ""
    if not base:
        return 0
    to_fetch: list[tuple[str, str]] = [(base, "other")]
    for path in cfg.get("probe_paths") or []:
        to_fetch.append(
            (urljoin(base.rstrip("/") + "/", path.lstrip("/")), role_for_url_or_text(path, roles))
        )

    seen: set[str] = set()
    max_pages = max(8, int(cfg.get("fetch_pages_per_role") or 2) * max(len(roles), 1))
    while to_fetch and pages < max_pages:
        url, role_hint = to_fetch.pop(0)
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        html = fetch_html(url, timeout)
        if not html:
            continue
        pages += 1
        collect_from_html(html, url, host, role_hint, "site_crawl", "", found)
        links = extract_links(html, url)
        for href in list(links.faculty_urls) + list(links.other_urls):
            if not href or not same_registrable_host(base, href):
                continue
            tag = role_for_url_or_text(href, roles)
            if tag == "other":
                continue
            to_fetch.append((href, tag))
    return pages


def build_queries(name: str, host: str, cfg: dict[str, Any], roles: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """(query, role_tag) pairs — one primary phrase per role, then optional site: queries."""
    out: list[tuple[str, str]] = []
    q_templates = cfg.get("query_templates") or [
        '"{name}" "{phrase}" email OR contact OR @',
    ]
    site_templates = cfg.get("site_query_templates") or []
    for role in roles:
        tag = role["tag"]
        phrases = role.get("phrases") or [role.get("label") or tag]
        phrase = phrases[0]
        for tmpl in q_templates[:1]:
            out.append((tmpl.format(name=name, phrase=phrase, host=host), tag))
        if host:
            for tmpl in site_templates[:1]:
                out.append((tmpl.format(name=name, phrase=phrase, host=host), tag))
    return out


def search_one_college(college: sqlite3.Row, cfg: dict[str, Any], logger: logging.Logger) -> dict[str, Any]:
    roles = list(cfg.get("roles") or [])
    host = site_host(college["web_url"] or "")
    name = clean_college_name(college["name"], college["district"] or "")
    engines = tuple(cfg.get("engines") or ()) or None
    max_results = int(cfg.get("max_results") or 8)
    fetch_per_role = int(cfg.get("fetch_pages_per_role") or 2)
    timeout = float(cfg.get("fetch_timeout") or 12)
    found: dict[tuple[str, str], dict[str, Any]] = {}
    results = 0
    pages_opened = 0

    if cfg.get("crawl_college_site", True) and college["web_url"]:
        try:
            pages_opened += crawl_college_site(college["web_url"], host, cfg, roles, found)
        except Exception as exc:
            logger.debug("site crawl error %s: %s", college["aishe_code"], exc)

    queries = build_queries(name, host, cfg, roles)
    fetched_by_role: dict[str, int] = {}
    for query, role_tag in queries:
        try:
            hits = multi_search.search(
                query,
                max_results=max_results,
                engines=engines,
                log=lambda m: (logger.info if "paused" in m or "cooling" in m else logger.debug)(m),
            )
        except SearchBlocked as exc:
            return {"college": college, "blocked": str(exc)}
        results += len(hits)
        for hit in hits:
            title = hit.get("title") or ""
            snippet = hit.get("snippet") or ""
            url = hit.get("url") or ""
            # Emails sometimes appear in SERP snippets
            blob = f"{title} {snippet}"
            for m in re.finditer(
                r"(?i)[a-z0-9][a-z0-9._%+\-]*@[a-z0-9][a-z0-9.\-]*\.[a-z]{2,}",
                blob,
            ):
                email = m.group(0).lower().rstrip(".,;:)>]}")
                if keep_email(email, host):
                    tag = role_for_email(email, role_tag)
                    found.setdefault(
                        (email, tag),
                        {
                            "email": email,
                            "role_tag": tag,
                            "source_url": url,
                            "search_query": query,
                            "result_title": title,
                        },
                    )
            if not url:
                continue
            page_host = urlparse(url).netloc.lower().removeprefix("www.")
            # Prefer college domain; still allow edu/ac pages
            on_college = bool(host and (page_host == host or page_host.endswith("." + host)))
            if host and not on_college and ".edu" not in page_host and ".ac." not in page_host:
                continue
            if fetched_by_role.get(role_tag, 0) >= fetch_per_role:
                continue
            html = fetch_html(url, timeout)
            if not html:
                continue
            fetched_by_role[role_tag] = fetched_by_role.get(role_tag, 0) + 1
            pages_opened += 1
            collect_from_html(html, url, host, role_tag, query, title, found)

    return {
        "college": college,
        "emails": list(found.values()),
        "results": results,
        "pages": pages_opened,
        "host": host,
    }


def export_emails(conn: sqlite3.Connection, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT e.aishe_code, e.college_name, c.district, c.state, e.email, e.role_tag,
               e.source_url, e.search_query, e.found_at
        FROM student_body_emails e
        JOIN colleges c ON c.aishe_code = e.aishe_code
        ORDER BY c.state, c.district, e.college_name, e.role_tag, e.email
        """
    ).fetchall()
    cols = [
        "aishe_code", "college_name", "district", "state", "email", "role_tag",
        "source_url", "search_query", "found_at",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def print_status(conn: sqlite3.Connection) -> None:
    print("Student-body search stats:")
    for k, v in student_body_stats(conn).items():
        print(f"  {k:28} {v}")
    sample = conn.execute(
        """
        SELECT college_name, role_tag, email FROM student_body_emails
        ORDER BY found_at DESC LIMIT 12
        """
    ).fetchall()
    if sample:
        print("\nRecent emails:")
        for r in sample:
            print(f"  {r['role_tag']:16} {r['email']:40} {r['college_name'][:40]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find student-body / cell emails via search + site crawl")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None)
    parser.add_argument("--district", nargs="+", default=None)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--retry-empty", action="store_true",
                        help="Re-queue colleges whose earlier search returned 0 emails")
    parser.add_argument("--export", type=Path, default=None)
    args = parser.parse_args()

    cfg = load_config(resolve_project_path(args.config))
    conn = connect(resolve_db_path(args.db or cfg.get("db_path")))

    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        n = export_emails(conn, path)
        print(f"Exported {n} rows -> {path}")
        return 0

    queued = init_student_body_schema(conn)
    logger = setup_logging()
    if queued:
        logger.info("Queued %s new colleges into student_body_search_queue", queued)
    if args.retry_empty:
        logger.info("Re-queued %s colleges that had 0 emails", requeue_empty(conn))

    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 2)
    blocked_pause = float(cfg.get("blocked_pause_seconds") or 300)
    engines = cfg.get("engines") or ["seznam", "brave", "mojeek"]
    logger.info("Engines: %s | workers %s | limit %s", ", ".join(engines), workers, limit or "all pending")
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones(
        "College student-body email search",
        cfg.get("notify_milestones") or [50, 75],
        log=logger.info,
    )

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: student-body email scrape",
            f"This run: {target} colleges ({pending} pending)",
            tags="hourglass_flowing_sand",
        )

    done = found = 0
    started = time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while not limit or done < limit:
            take = workers * 4 if not limit else min(workers * 4, limit - done)
            batch = claim_colleges(conn, take, args.state, args.district)
            if not batch:
                logger.info("No pending colleges left for this filter.")
                break
            blocked = False
            for res in pool.map(lambda c: search_one_college(c, cfg, logger), batch):
                college = res["college"]
                if "blocked" in res:
                    requeue_college(conn, college["aishe_code"], f"blocked: {res['blocked']}")
                    blocked = True
                    continue
                emails = res["emails"]
                done += 1
                serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                if emails:
                    n = save_emails(conn, college["aishe_code"], college["name"], emails)
                    found += 1
                    labels = ", ".join(sorted({e["role_tag"] for e in emails}))
                    logger.info(
                        "%s FOUND  %-50s -> %s email(s) [%s]",
                        serial, college["name"][:50], n or len(emails), labels,
                    )
                    finish_college(conn, college["aishe_code"], "found", res["results"], len(emails))
                else:
                    logger.info(
                        "%s none   %-50s (%s results, %s pages)",
                        serial, college["name"][:50], res["results"], res.get("pages", 0),
                    )
                    finish_college(conn, college["aishe_code"], "none", res["results"], 0)
                conn.commit()
                milestones.update(done, target, extra=f"Colleges with emails this run: {found}")
                if done % progress_every == 0:
                    hours = max((time.time() - started) / 3600, 1e-6)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"College student-body email search: {done}/{target}",
                            f"Progress: {done}/{target} | found {found}",
                            tags="chart_with_upwards_trend",
                        )
                    rate = done / hours
                    left_h = (target - done) / rate if rate else 0
                    logger.info(
                        "Progress: %s/%s (%.1f%%) | with emails %s (%.0f%%) | %.0f colleges/hour | ~%.1f h left",
                        done, target, 100 * done / max(target, 1), found,
                        100 * found / done if done else 0, rate, left_h,
                    )
            if blocked:
                logger.info("All search engines cooling down — pausing %.0f s", blocked_pause)
                time.sleep(blocked_pause)

    stats = student_body_stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s searched, %s with emails", done, found)
    for key, value in stats.items():
        logger.info("  %-28s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    hours = (time.time() - started) / 3600
    send_notification(
        f"Student-body email search finished: {found} colleges from {done} searched",
        f"This run: {done}/{target} colleges searched in {hours:.1f} h, {found} with at least one email.\n\n"
        + "\n".join(f"{k}: {v}" for k, v in stats.items()),
        log=logger.info,
    )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: student-body email scrape",
            f"{done} searched, {found} with emails in {hours:.1f} h",
            tags="white_check_mark",
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("Student-body email search stopped with an error", f"{type(exc).__name__}: {exc}")
        ntfy_notify(
            "Failed: student-body email scrape",
            f"{type(exc).__name__}: {exc}",
            tags="x",
            priority="high",
        )
        raise
