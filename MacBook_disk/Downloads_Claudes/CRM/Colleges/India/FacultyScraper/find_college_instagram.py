"""Find Instagram handles of Indian colleges via web search.

For each college in the colleges table: search  site:instagram.com "<College Name>",
take instagram.com/<handle> results, score each against the college name (result
title + handle), keep the best matches in college_instagram (resume-safe queue in
instagram_search_queue). Search engines: Jobs/multi_search.py (no Google).

    python3 find_college_instagram.py                       # all pending colleges
    python3 find_college_instagram.py --state Maharashtra --limit 500
    python3 find_college_instagram.py --district Pune Kolkata
    python3 find_college_instagram.py --status
    python3 find_college_instagram.py --export output/college_instagram.csv
    python3 find_college_instagram.py --export output/college_instagram.db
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
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import project_paths  # noqa: F401 — puts project root on sys.path

from faculty_db import connect
from instagram_db import (
    claim_colleges,
    count_pending,
    finish_college,
    init_instagram_schema,
    instagram_stats,
    requeue_college,
    requeue_empty,
    save_handles,
)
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

DEFAULT_INSTAGRAM_CONFIG = CONFIG_DIR / "instagram_config.json"
SUMMARY_WIDTH = 62

# instagram.com/<first path segment> values that are not accounts
_RESERVED_PATHS = {
    "p", "reel", "reels", "explore", "stories", "tv", "accounts", "about", "developer",
    "legal", "direct", "web", "s", "tags", "_u", "privacy", "help", "oauth", "static",
    "popular", "topics", "locations", "directory", "instagram",
}
_HANDLE_RE = re.compile(r"^[a-z0-9._]{1,30}$")
_TITLE_HANDLE_RE = re.compile(r"\(@([A-Za-z0-9._]{1,30})\)")
_STOP = {"of", "and", "the", "for", "in", "at", "to", "a", "an"}
# Words most college names share; a match needs the name's other (distinctive) words
_GENERIC = {
    "college", "colleges", "institute", "institution", "university", "school", "academy",
    "mahavidyalaya", "vidyalaya", "mahila", "girls", "women", "womens", "government", "govt",
    "degree", "arts", "science", "sciences", "commerce", "engineering", "technology",
    "technical", "management", "pharmacy", "pharmaceutical", "education", "studies",
    "research", "polytechnic", "medical", "nursing", "law", "teacher", "teachers",
    "training", "centre", "center", "campus", "shri", "sri", "smt", "dr", "st", "post",
    "graduate", "pg", "ug", "b", "ed", "india", "first", "grade",
}
_STATE_CODES = {"MP", "UP", "AP", "HP", "WB", "TN", "JK", "J&K", "UK", "MH", "KA", "RJ", "GJ", "CG", "HR", "OD"}
_INSTITUTION_RE = re.compile(
    r"college|institut|\binst\b|school|universit|vid[h]?yalaya|vidyapeeth|academy|polytechnic|"
    r"hospital|kendra|mahavid",
    re.IGNORECASE,
)


def load_instagram_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class _ElapsedFormatter(logging.Formatter):
    """Adds +H:MM:SS since the script started after the timestamp."""

    def format(self, record: logging.LogRecord) -> str:
        secs = int(record.relativeCreated / 1000)
        record.elapsed = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        return super().format(record)


def setup_logging() -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"instagram_{stamp}.log"
    logger = logging.getLogger("college_instagram")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def clean_college_name(name: str, district: str = "") -> str:
    """AISHE name -> search name: drop '(Inst. Code - 031)', address parts after the
    comma segment naming the institution, and a trailing district / state code."""
    text = re.sub(r"\([^)]*\)", " ", name or "")
    text = re.sub(r"\s+", " ", text).strip(" ,.-")
    parts = [p.strip(" ,.-") for p in text.split(",") if p.strip(" ,.-")]
    named = [p for p in parts if _INSTITUTION_RE.search(p)]
    if named:
        text = named[0]
    elif len(parts) > 1 and len(parts[-1].split()) <= 3:
        text = ", ".join(parts[:-1])
    words = text.split()
    if len(words) > 3 and words[-1].upper() in _STATE_CODES:
        words = words[:-1]
    place = (district or "").strip().lower()
    if place and len(words) > 3 and " ".join(words[-len(place.split()):]).lower() == place:
        words = words[: -len(place.split())]
    return " ".join(words).strip(" ,.-")


def _acronyms(college_name: str) -> set[str]:
    """'Shri Ram College of Commerce' -> {'srcc', 'srcoc'}; only 3+ letters."""
    words = re.findall(r"[a-z0-9]+", college_name.lower())
    out = {
        "".join(w[0] for w in words),
        "".join(w[0] for w in words if w not in _STOP),
    }
    return {a for a in out if len(a) >= 3}


def handle_from_url(url: str) -> str:
    parsed = urlparse(url or "")
    if not parsed.netloc.lower().endswith("instagram.com"):
        return ""
    first = (parsed.path or "/").strip("/").split("/", 1)[0].lower().strip(".")
    if not first or first in _RESERVED_PATHS or not _HANDLE_RE.match(first):
        return ""
    return first


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in _STOP and len(t) > 1]


def match_score(college_name: str, handle: str, title: str, district: str = "") -> float:
    """0..1: share of the college name's words found in the result title or the handle,
    weighted towards distinctive words (not 'college', 'institute', ...)."""
    words = _tokens(college_name)
    if not words:
        return 0.0
    title_words = set(_tokens(title))
    flat_handle = re.sub(r"[._]", "", handle.lower())

    def found(word: str) -> bool:
        return word in title_words or (len(word) >= 4 and word in flat_handle)

    all_share = sum(found(w) for w in words) / len(words)
    # The search phrase was the exact college name, so an acronym handle (srcc, coep) is a match
    distinct = [w for w in words if w not in _GENERIC]
    acronym_hit = bool(distinct) and any(
        flat_handle.startswith(a) or (len(a) >= 4 and a in flat_handle) for a in _acronyms(college_name)
    )
    if acronym_hit:
        return round(max(0.7, 0.7 + 0.3 * all_share), 2)
    if distinct:
        distinct_share = sum(found(w) for w in distinct) / len(distinct)
        if distinct_share == 0:
            return round(0.3 * all_share, 2)
        return round(0.7 * distinct_share + 0.3 * all_share, 2)
    # Only generic words (e.g. 'Government Degree College'): require the district as well
    place = (district or "").lower()
    in_place = bool(place) and (place in (title or "").lower() or place.replace(" ", "") in flat_handle)
    return round(all_share * (1.0 if in_place else 0.5), 2)


def search_one_college(college: sqlite3.Row, cfg: dict[str, Any], logger: logging.Logger) -> dict[str, Any]:
    """Network only (runs in a worker thread); the main thread writes results."""
    district = college["district"] or ""
    name = clean_college_name(college["name"], district)
    min_score = float(cfg.get("min_match_score", 0.6))
    engines = tuple(cfg.get("engines") or ()) or None
    results, best = 0, {}
    for template in cfg.get("query_templates") or ['site:instagram.com "{name}"']:
        query = template.format(name=name, district=district, state=college["state"] or "")
        try:
            hits = multi_search.search(
                query,
                max_results=int(cfg.get("max_results", 10)),
                engines=engines,
                log=lambda m: (logger.info if "paused" in m or "cooling" in m else logger.debug)(m),
            )
        except SearchBlocked as exc:
            return {"college": college, "blocked": str(exc)}
        results += len(hits)
        for hit in hits:
            handle = handle_from_url(hit["url"])
            title = hit.get("title") or ""
            m = _TITLE_HANDLE_RE.search(title)
            if not handle and m:
                handle = m.group(1).lower()
            if not handle:
                continue
            score = match_score(name, handle, title, district)
            if score >= min_score and score > best.get(handle, {}).get("score", -1):
                best[handle] = {"handle": handle, "score": score, "query": query, "title": title[:200]}
        if best:
            break
    keep = sorted(best.values(), key=lambda h: -h["score"])[: int(cfg.get("max_handles_per_college", 3))]
    return {"college": college, "handles": keep, "results": results, "query_name": name}


def export_handles(conn: sqlite3.Connection, path: Path, primary_only: bool) -> int:
    rows = conn.execute(
        f"""
        SELECT i.aishe_code, i.college_name, c.district, c.state, i.instagram_handle,
               i.instagram_url, i.is_primary, i.match_score, i.found_at
        FROM college_instagram i JOIN colleges c ON c.aishe_code = i.aishe_code
        {"WHERE i.is_primary = 1" if primary_only else ""}
        ORDER BY c.state, c.district, i.college_name, i.is_primary DESC
        """
    ).fetchall()
    cols = ["aishe_code", "college_name", "district", "state", "instagram_handle",
            "instagram_url", "is_primary", "match_score", "found_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".db":
        if path.exists():
            path.unlink()
        out = sqlite3.connect(str(path))
        out.execute(
            "CREATE TABLE college_instagram (aishe_code TEXT, college_name TEXT, district TEXT, "
            "state TEXT, instagram_handle TEXT, instagram_url TEXT, is_primary INTEGER, "
            "match_score REAL, found_at TEXT)"
        )
        out.executemany(f"INSERT INTO college_instagram VALUES ({','.join('?' * len(cols))})",
                        [tuple(r) for r in rows])
        out.commit()
        out.close()
    else:
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(cols)
            writer.writerows(tuple(r) for r in rows)
    return len(rows)


def print_status(conn: sqlite3.Connection) -> None:
    print("Instagram search stats:")
    for k, v in instagram_stats(conn).items():
        print(f"  {k:24} {v}")
    sample = conn.execute(
        """
        SELECT college_name, instagram_handle, match_score FROM college_instagram
        WHERE is_primary = 1 ORDER BY found_at DESC LIMIT 10
        """
    ).fetchall()
    if sample:
        print("\nRecent handles:")
        for r in sample:
            print(f"  @{r['instagram_handle']:30} {r['match_score']:.2f}  {r['college_name'][:60]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find college Instagram handles via web search")
    parser.add_argument("--db", type=Path, default=None, help="SQLite DB path")
    parser.add_argument("--config", type=Path, default=DEFAULT_INSTAGRAM_CONFIG)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None, help="Only these states")
    parser.add_argument("--district", nargs="+", default=None, help="Only these districts")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--retry-empty", action="store_true",
                        help="Re-queue colleges whose earlier search returned 0 results")
    parser.add_argument("--export", type=Path, default=None,
                        help="Export handles to .csv or .db (just this table) and exit")
    parser.add_argument("--primary-only", action="store_true",
                        help="With --export: one (best) handle per college")
    args = parser.parse_args()

    cfg = load_instagram_config(resolve_project_path(args.config))
    conn = connect(resolve_db_path(args.db or cfg.get("db_path")))

    # Read-only actions: no schema/queue writes, so they work while a search run is going
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        n = export_handles(conn, path, args.primary_only)
        print(f"Exported {n} rows -> {path}")
        return 0

    queued = init_instagram_schema(conn)
    logger = setup_logging()
    if queued:
        logger.info("Queued %s colleges for Instagram search", queued)
    if args.retry_empty:
        logger.info("Re-queued %s colleges that had 0 search results", requeue_empty(conn))
    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 2)
    blocked_pause = float(cfg.get("blocked_pause_seconds") or 300)
    logger.info("Query: %s | min score %.2f | workers %s | limit %s",
                (cfg.get("query_templates") or ['site:instagram.com "{name}"'])[0],
                float(cfg.get("min_match_score", 0.6)), workers, limit or "all pending")
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones("College Instagram search", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    done = found = 0
    started = time.time()

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: College Instagram search",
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
                handles = res["handles"]
                done += 1
                serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                if handles:
                    save_handles(conn, college["aishe_code"], college["name"], handles)
                    found += 1
                    logger.info("%s FOUND  %-55s -> %s", serial, college["name"][:55],
                                ", ".join(f"@{h['handle']} ({h['score']:.2f})" for h in handles))
                else:
                    logger.info("%s none   %-55s (%s results)", serial, college["name"][:55], res["results"])
                finish_college(conn, college["aishe_code"], "found" if handles else "none", res["results"])
                conn.commit()
                milestones.update(done, target, extra=f"Instagram handles found this run: {found}")
                if done % progress_every == 0:
                    hours = max((time.time() - started) / 3600, 1e-6)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"College Instagram search: {done}/{target}",
                            f"Progress: {done}/{target} | found {found}",
                            tags="chart_with_upwards_trend",
                        )
                    rate = done / hours
                    left_h = (target - done) / rate if rate else 0
                    logger.info(
                        "Progress: %s/%s (%.1f%%) | found %s (%.0f%%) | %.0f colleges/hour | ~%.1f h left",
                        done, target, 100 * done / max(target, 1), found, 100 * found / done, rate, left_h,
                    )
            if blocked:
                logger.info("All search engines cooling down — pausing %.0f s", blocked_pause)
                time.sleep(blocked_pause)

    stats = instagram_stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s searched, %s with a handle", done, found)
    for key, value in stats.items():
        logger.info("  %-24s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    hours = (time.time() - started) / 3600
    send_notification(
        f"College Instagram search finished: {found} handles from {done} colleges",
        f"This run: {done}/{target} colleges searched in {hours:.1f} h, {found} with an Instagram handle.\n\n"
        + "\n".join(f"{k}: {v}" for k, v in stats.items()),
        log=logger.info,
    )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: College Instagram search",
            f"searched {done}, found {found}",
            tags="white_check_mark",
        )

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("College Instagram search stopped with an error", f"{type(exc).__name__}: {exc}")
        raise
