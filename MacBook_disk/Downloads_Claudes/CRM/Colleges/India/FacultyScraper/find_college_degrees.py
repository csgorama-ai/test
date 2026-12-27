"""Find degrees offered by Indian colleges via web search of their own websites.

For each college that already has a website: search
    site:<college host> <name> (courses OR programmes) (BA OR BSc OR ...)
with the same engines as the recent college lookups (Bing, then Yandex —
Jobs/multi_search.py). A college usually offers several degrees. Every one
found is stored as its own row in college_degrees. Titles, snippets, and the
course pages from the search are all read, and the list is not cut after the
first degree.

    python3 find_college_degrees.py
    python3 find_college_degrees.py --state Karnataka --limit 100
    python3 find_college_degrees.py --district Kolkata --limit 50
    python3 find_college_degrees.py --status
    python3 find_college_degrees.py --export output/college_degrees.csv
"""

from __future__ import annotations

import argparse
import os
import csv
import json
import logging
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

import project_paths  # noqa: F401 — puts project root on sys.path

from degree_db import (
    claim_colleges,
    count_pending,
    degree_stats,
    finish_college,
    init_degree_schema,
    requeue_college,
    requeue_empty,
    save_degrees,
)
from email_extract import normalize_web_url
from faculty_db import connect
from find_college_instagram import clean_college_name
from project_paths import CONFIG_DIR, LOGS_DIR, ensure_dirs, resolve_db_path, resolve_project_path

_JOBS_DIR = Path(__file__).resolve().parents[4] / "Jobs"
if str(_JOBS_DIR) not in sys.path:
    sys.path.insert(0, str(_JOBS_DIR))
import multi_search  # noqa: E402
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

from email_notify import Milestones, send_notification  # noqa: E402
from multi_search import SearchBlocked  # noqa: E402

DEFAULT_DEGREES_CONFIG = CONFIG_DIR / "degrees_config.json"
SUMMARY_WIDTH = 62
USER_AGENT = (
    "Mozilla/5.0 (compatible; CRM/CollegesResearchBot/1.0; "
    "+https://local.research; academic contact discovery)"
)

# (canonical, full name, pattern, require the letters in the match to be uppercase)
# Longer / less ambiguous forms are listed first so their spans win.
_DEGREE_SPECS: list[tuple[str, str, re.Pattern[str], bool]] = [
    ("MBBS", "Bachelor of Medicine and Bachelor of Surgery",
     re.compile(r"\bM\.?\s?B\.?\s?B\.?\s?S\.?\b|\bBachelor of Medicine\b", re.I), False),
    ("BAMS", "Bachelor of Ayurvedic Medicine and Surgery",
     re.compile(r"\bB\.?\s?A\.?\s?M\.?\s?S\.?\b", re.I), False),
    ("BHMS", "Bachelor of Homeopathic Medicine and Surgery",
     re.compile(r"\bB\.?\s?H\.?\s?M\.?\s?S\.?\b", re.I), False),
    ("BDS", "Bachelor of Dental Surgery",
     re.compile(r"\bB\.?\s?D\.?\s?S\.?\b|\bBachelor of Dental Surgery\b", re.I), False),
    ("B.Tech.", "Bachelor of Technology",
     re.compile(r"\bB\.?\s?Tech(?:nology)?\.?\b|\bBachelor of Technology\b", re.I), False),
    ("M.Tech.", "Master of Technology",
     re.compile(r"\bM\.?\s?Tech(?:nology)?\.?\b|\bMaster of Technology\b", re.I), False),
    ("B.E.", "Bachelor of Engineering",
     re.compile(r"\bB\.E\.?\b|\bBachelor of Engineering\b", re.I), False),
    ("B.Sc.", "Bachelor of Science",
     re.compile(r"\bB\.?\s?Sc\.?\b|\bBSC\b|\bBachelor of Science\b", re.I), False),
    ("M.Sc.", "Master of Science",
     re.compile(r"\bM\.?\s?Sc\.?\b|\bMSC\b|\bMaster of Science\b", re.I), False),
    ("B.Com.", "Bachelor of Commerce",
     re.compile(r"\bB\.?\s?Com\.?\b|\bBCOM\b|\bBachelor of Commerce\b", re.I), False),
    ("M.Com.", "Master of Commerce",
     re.compile(r"\bM\.?\s?Com\.?\b|\bMCOM\b|\bMaster of Commerce\b", re.I), False),
    ("B.Ed.", "Bachelor of Education",
     re.compile(r"\bB\.?\s?Ed\.?\b|\bBED\b|\bBachelor of Education\b"), False),
    ("M.Ed.", "Master of Education",
     re.compile(r"\bM\.?\s?Ed\.?\b|\bMED\b|\bMaster of Education\b"), False),
    ("B.Pharm.", "Bachelor of Pharmacy",
     re.compile(r"\bB\.?\s?Pharm(?:acy)?\.?\b|\bBachelor of Pharmacy\b", re.I), False),
    ("M.Pharm.", "Master of Pharmacy",
     re.compile(r"\bM\.?\s?Pharm(?:acy)?\.?\b|\bMaster of Pharmacy\b", re.I), False),
    ("B.Voc.", "Bachelor of Vocation",
     re.compile(r"\bB\.?\s?Voc(?:ation)?\.?\b|\bBachelor of Vocation\b", re.I), False),
    ("MBA", "Master of Business Administration",
     re.compile(r"\bM\.?\s?B\.?\s?A\.?\b|\bMaster of Business Administration\b", re.I), False),
    ("MCA", "Master of Computer Applications",
     re.compile(r"\bM\.?\s?C\.?\s?A\.?\b|\bMaster of Computer Applications\b", re.I), False),
    ("BBA", "Bachelor of Business Administration",
     re.compile(r"\bB\.?\s?B\.?\s?A\.?\b|\bBachelor of Business Administration\b", re.I), False),
    ("BCA", "Bachelor of Computer Applications",
     re.compile(r"\bB\.?\s?C\.?\s?A\.?\b|\bBachelor of Computer Applications\b", re.I), False),
    ("LL.B.", "Bachelor of Laws",
     re.compile(r"\bLL\.?\s?B\.?\b|\bBachelor of Laws\b", re.I), False),
    ("LL.M.", "Master of Laws",
     re.compile(r"\bLL\.?\s?M\.?\b|\bMaster of Laws\b", re.I), False),
    ("M.Phil.", "Master of Philosophy",
     re.compile(r"\bM\.?\s?Phil\.?\b|\bMaster of Philosophy\b", re.I), False),
    ("Ph.D.", "Doctor of Philosophy",
     re.compile(r"\bPh\.?\s?D\.?\b|\bDoctor of Philosophy\b", re.I), False),
    ("PG Diploma", "Post Graduate Diploma",
     re.compile(r"\bP\.?\s?G\.?\s?Diploma\b|\bPost\s*Graduate Diploma\b", re.I), False),
    ("B.A.", "Bachelor of Arts",
     re.compile(r"\bB\.?\s?A\.?\b|\bBachelor of Arts\b"), True),
    ("M.A.", "Master of Arts",
     re.compile(r"\bM\.?\s?A\.?\b|\bMaster of Arts\b"), True),
]


def load_degrees_config(path: Path) -> dict[str, Any]:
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
    log_path = LOGS_DIR / f"degrees_{stamp}.log"
    logger = logging.getLogger("college_degrees")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


_QUERY_SKIP = {
    "the", "of", "and", "for", "college", "colleges", "institute", "institution",
    "university", "school", "society", "societys", "shri", "sri", "smt", "dr",
    "government", "govt", "new", "arts", "science", "commerce", "degree",
}


def _query_token(name: str, host: str) -> str:
    """One distinctive word so Bing keeps site: and still matches this college."""
    for word in re.findall(r"[A-Za-z0-9]+", name or ""):
        if len(word) >= 3 and word.lower() not in _QUERY_SKIP:
            return word
    label = host.split(".")[0]
    return label or host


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


def _overlaps(span: tuple[int, int], taken: list[tuple[int, int]]) -> bool:
    start, end = span
    return any(start < other_end and end > other_start for other_start, other_end in taken)


def _letters_upper(fragment: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", fragment)
    return bool(letters) and letters.isupper()


def extract_degrees(text: str) -> list[tuple[str, str]]:
    """Canonical degrees mentioned in text, longest/specific matches first."""
    if not text:
        return []
    found: dict[str, str] = {}
    taken: list[tuple[int, int]] = []
    for canonical, name, pattern, require_upper in _DEGREE_SPECS:
        for match in pattern.finditer(text):
            if _overlaps(match.span(), taken):
                continue
            fragment = match.group(0)
            if require_upper and not (_letters_upper(fragment) or fragment.lower().startswith("bachelor")
                                       or fragment.lower().startswith("master")):
                continue
            taken.append(match.span())
            found.setdefault(canonical, name)
    return list(found.items())


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<script\b.*?>.*?</script>", " ", html)
    html = re.sub(r"(?is)<style\b.*?>.*?</style>", " ", html)
    html = re.sub(r"(?is)<[^>]+>", " ", html)
    return unescape(re.sub(r"\s+", " ", html))


def fetch_page_text(url: str, timeout: float) -> str:
    try:
        with httpx.Client(headers={"User-Agent": USER_AGENT}, verify=False, follow_redirects=True,
                          timeout=timeout) as client:
            resp = client.get(url)
        ctype = (resp.headers.get("content-type") or "").lower()
        if resp.status_code >= 400 or ("html" not in ctype and "text/" not in ctype and ctype):
            return ""
        return html_to_text(resp.text[:400_000])
    except Exception:
        return ""


def _course_page_rank(hit: dict[str, Any]) -> int:
    """Lower is better: course / programme pages list the full set of degrees."""
    blob = f"{hit.get('url') or ''} {hit.get('title') or ''}".lower()
    score = 0
    for word in ("programme", "program", "course", "academic", "admission",
                 "undergraduate", "postgraduate", "syllabus"):
        if word in blob:
            score -= 1
    return score


def _remember(found: dict[str, dict[str, str]], pairs: list[tuple[str, str]], source_url: str, query: str) -> None:
    for degree, name in pairs:
        found.setdefault(degree, {
            "degree": degree,
            "degree_name": name,
            "source_url": source_url,
            "query": query,
        })


def search_one_college(college: sqlite3.Row, cfg: dict[str, Any], logger: logging.Logger) -> dict[str, Any]:
    """Network only (runs in a worker thread); the main thread writes results."""
    host = site_host(college["web_url"] or "")
    if not host:
        return {"college": college, "degrees": [], "results": 0, "error": "no website host"}
    name = clean_college_name(college["name"], college["district"] or "")
    engines = tuple(cfg.get("engines") or ()) or None
    max_results = int(cfg.get("max_results", 6))
    fetch_pages = int(cfg.get("fetch_pages", 3))
    fetch_timeout = float(cfg.get("fetch_timeout", 12))
    # Bing drops site: when the query contains OR. A quoted name token keeps the
    # results on this college, including hosts shared by many colleges.
    token = _query_token(name, host)
    queries = [f'site:{host} "{token}" programmes', f'site:{host} "{token}" courses']
    found: dict[str, dict[str, str]] = {}
    results = 0
    hits: list[dict[str, Any]] = []
    query_used = queries[0]
    for query in queries:
        query_used = query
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
            blob = f"{hit.get('title') or ''} {hit.get('snippet') or ''}"
            _remember(found, extract_degrees(blob), hit.get("url") or "", query)
        if hits:
            break
    if hits and fetch_pages > 0:
        opened = 0
        for hit in sorted(hits, key=_course_page_rank):
            if opened >= fetch_pages:
                break
            url = hit.get("url") or ""
            page_host = urlparse(url).netloc.lower().removeprefix("www.")
            if not url or not page_host.endswith(host):
                continue
            text = fetch_page_text(url, fetch_timeout)
            opened += 1
            _remember(found, extract_degrees(text), url, query_used)
    return {"college": college, "degrees": list(found.values()), "results": results, "host": host}


def export_degrees(conn: sqlite3.Connection, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT d.aishe_code, d.college_name, c.district, c.state, d.degree, d.degree_name,
               d.source_url, d.found_at
        FROM college_degrees d JOIN colleges c ON c.aishe_code = d.aishe_code
        ORDER BY c.state, c.district, d.college_name, d.degree
        """
    ).fetchall()
    cols = ["aishe_code", "college_name", "district", "state", "degree", "degree_name",
            "source_url", "found_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def print_status(conn: sqlite3.Connection) -> None:
    print("Degree search stats:")
    for k, v in degree_stats(conn).items():
        print(f"  {k:24} {v}")
    sample = conn.execute(
        """
        SELECT college_name, degree FROM college_degrees
        ORDER BY found_at DESC LIMIT 12
        """
    ).fetchall()
    if sample:
        print("\nRecent degrees:")
        for r in sample:
            print(f"  {r['degree']:12} {r['college_name'][:60]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find degrees offered by colleges via web search")
    parser.add_argument("--db", type=Path, default=None, help="SQLite DB path")
    parser.add_argument("--config", type=Path, default=DEFAULT_DEGREES_CONFIG)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None, help="Only these states")
    parser.add_argument("--district", nargs="+", default=None, help="Only these districts")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--retry-empty", action="store_true",
                        help="Re-queue colleges whose earlier search returned 0 results")
    parser.add_argument("--export", type=Path, default=None, help="Export degrees to CSV and exit")
    args = parser.parse_args()

    cfg = load_degrees_config(resolve_project_path(args.config))
    conn = connect(resolve_db_path(args.db or cfg.get("db_path")))

    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        n = export_degrees(conn, path)
        print(f"Exported {n} rows -> {path}")
        return 0

    queued = init_degree_schema(conn)
    logger = setup_logging()
    if queued:
        logger.info("Queued %s colleges that have a website", queued)
    if args.retry_empty:
        logger.info("Re-queued %s colleges that had 0 search results", requeue_empty(conn))
    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 2)
    blocked_pause = float(cfg.get("blocked_pause_seconds") or 300)
    engines = cfg.get("engines") or ["bing", "yandex"]
    logger.info("Engines: %s | workers %s | limit %s", ", ".join(engines), workers, limit or "all pending")
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones("College degree search", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    done = found = 0
    started = time.time()

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: College degree search",
            f"This run: {target} | ntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )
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
                degrees = res["degrees"]
                done += 1
                serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                if res.get("error"):
                    finish_college(conn, college["aishe_code"], "none", 0, 0, res["error"])
                    logger.info("%s skip   %-55s (%s)", serial, college["name"][:55], res["error"])
                elif degrees:
                    save_degrees(conn, college["aishe_code"], college["name"], degrees)
                    found += 1
                    labels = ", ".join(d["degree"] for d in degrees)
                    logger.info("%s FOUND  %-55s -> %s", serial, college["name"][:55], labels)
                    finish_college(conn, college["aishe_code"], "found", res["results"], len(degrees))
                else:
                    logger.info("%s none   %-55s (%s results)", serial, college["name"][:55], res["results"])
                    finish_college(conn, college["aishe_code"], "none", res["results"], 0)
                conn.commit()
                milestones.update(done, target, extra=f"Colleges with degrees this run: {found}")
                if done % progress_every == 0:
                    hours = max((time.time() - started) / 3600, 1e-6)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"College degree search: {done}/{target}",
                            f"Progress: {done}/{target} | found {found}",
                            tags="chart_with_upwards_trend",
                        )
                    rate = done / hours
                    left_h = (target - done) / rate if rate else 0
                    logger.info(
                        "Progress: %s/%s (%.1f%%) | with degrees %s (%.0f%%) | %.0f colleges/hour | ~%.1f h left",
                        done, target, 100 * done / max(target, 1), found, 100 * found / done, rate, left_h,
                    )
            if blocked:
                logger.info("All search engines cooling down — pausing %.0f s", blocked_pause)
                time.sleep(blocked_pause)

    stats = degree_stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s searched, %s with degrees", done, found)
    for key, value in stats.items():
        logger.info("  %-24s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    hours = (time.time() - started) / 3600
    send_notification(
        f"College degree search finished: {found} colleges from {done} searched",
        f"This run: {done}/{target} colleges searched in {hours:.1f} h, {found} with at least one degree.\n\n"
        + "\n".join(f"{k}: {v}" for k, v in stats.items()),
        log=logger.info,
    )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: College degree search",
            f"searched {done}, found {found}",
            tags="white_check_mark",
        )

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("College degree search stopped with an error", f"{type(exc).__name__}: {exc}")
        raise
