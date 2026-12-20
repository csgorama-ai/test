"""Find X (Twitter) handles of Indian colleges via web search.

For each college: search  site:x.com "<College Name>", take x.com/<handle> results,
score the account name (from the result title, not tweet text) + handle against the
college name, keep the best matches in college_x. Resumable (x_search_queue).
Search engine: Jobs/multi_search.py (Bing; no Google).

    python3 find_college_x.py                          # all pending colleges
    python3 find_college_x.py --state Maharashtra --limit 500
    python3 find_college_x.py --status
    python3 find_college_x.py --export output/college_x.csv --primary-only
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

import project_paths  # noqa: F401 — puts project root + Jobs/ on sys.path

import multi_search
from college_x_db import (
    claim_colleges,
    connect,
    count_pending,
    finish_college,
    import_colleges,
    requeue_college,
    requeue_empty,
    save_handles,
    stats,
)
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

from email_notify import Milestones, send_notification
from multi_search import SearchBlocked
from project_paths import (
    DEFAULT_DB,
    DEFAULT_SEARCH_CONFIG,
    LOGS_DIR,
    SOURCE_COLLEGES_DB,
    ensure_dirs,
    resolve_project_path,
)

SUMMARY_WIDTH = 62
_X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
# x.com/<first path segment> values that are not accounts
_RESERVED = {
    "i", "home", "explore", "search", "hashtag", "intent", "share", "settings", "login", "signup",
    "tos", "privacy", "notifications", "messages", "compose", "about", "download", "jobs", "en",
    "account", "logout", "help", "x", "twitter",
}
_HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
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


def load_search_config(path: Path) -> dict[str, Any]:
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
    log_path = LOGS_DIR / f"college_x_{stamp}.log"
    logger = logging.getLogger("college_x")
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
    out = {"".join(w[0] for w in words), "".join(w[0] for w in words if w not in _STOP)}
    return {a for a in out if len(a) >= 3}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in _STOP and len(t) > 1]


def handle_from_url(url: str) -> str:
    parsed = urlparse(url or "")
    if parsed.netloc.lower() not in _X_HOSTS:
        return ""
    first = (parsed.path or "/").strip("/").split("/", 1)[0]
    if not first or first.lower() in _RESERVED or not _HANDLE_RE.match(first):
        return ""
    return first


def account_name(title: str) -> str:
    """'Fergusson College Official (@fc_1885official) / Posts / X' -> 'Fergusson College Official';
    'Bethune College on X: "..."' -> 'Bethune College'. Tweet text is never used."""
    m = re.match(r"\s*(.+?)\s*\(@[A-Za-z0-9_]{1,15}\)", title or "")
    if m:
        return m.group(1)
    m = re.match(r"\s*(.{2,80}?) on X\s*:", title or "")
    return m.group(1) if m else ""


def match_score(college_name: str, handle: str, name: str, district: str = "") -> float:
    """0..1: share of the college name's words found in the account name or the handle,
    weighted towards distinctive words (not 'college', 'institute', ...)."""
    words = _tokens(college_name)
    if not words:
        return 0.0
    name_words = set(_tokens(name))
    flat_handle = re.sub(r"[._]", "", handle.lower())

    def found(word: str) -> bool:
        return word in name_words or (len(word) >= 4 and word in flat_handle)

    all_share = sum(found(w) for w in words) / len(words)
    distinct = [w for w in words if w not in _GENERIC]
    # The search phrase was the exact college name, so an acronym handle (srcc, coep) is a match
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
    in_place = bool(place) and (place in (name or "").lower() or place.replace(" ", "") in flat_handle)
    return round(all_share * (1.0 if in_place else 0.5), 2)


def search_one_college(college: sqlite3.Row, cfg: dict[str, Any], logger: logging.Logger) -> dict[str, Any]:
    """Network only (runs in a worker thread); the main thread writes results."""
    district = college["district"] or ""
    name = clean_college_name(college["name"], district)
    min_score = float(cfg.get("min_match_score", 0.6))
    engines = tuple(cfg.get("engines") or ()) or None
    results, best = 0, {}
    for template in cfg.get("query_templates") or ['site:x.com "{name}"']:
        query = template.format(name=name, district=district, state=college["state"] or "")
        try:
            hits = multi_search.search(query, max_results=int(cfg.get("max_results", 10)),
                                       engines=engines,
                                       log=lambda m: (logger.info if "paused" in m or "cooling" in m
                                                      else logger.debug)(m))
        except SearchBlocked as exc:
            return {"college": college, "blocked": str(exc)}
        results += len(hits)
        for hit in hits:
            handle = handle_from_url(hit["url"])
            if not handle:
                continue
            title = hit.get("title") or ""
            score = match_score(name, handle, account_name(title), district)
            key = handle.lower()
            if score >= min_score and score > best.get(key, {}).get("score", -1):
                best[key] = {"handle": handle, "url": f"https://x.com/{handle}", "score": score,
                             "query": query, "title": title[:200]}
        if best:
            break
    ranked = sorted(best.values(), key=lambda h: -h["score"])
    if ranked:
        floor = ranked[0]["score"] - float(cfg.get("keep_within_best", 0.1))
        ranked = [h for h in ranked if h["score"] >= floor]
    keep = ranked[: int(cfg.get("max_handles_per_college", 3))]
    return {"college": college, "handles": keep, "results": results}


def export_handles(conn: sqlite3.Connection, path: Path, primary_only: bool) -> int:
    rows = conn.execute(
        f"""
        SELECT h.aishe_code, h.college_name, c.district, c.state, h.x_handle, h.x_url,
               h.is_primary, h.match_score, h.found_at
        FROM college_x h JOIN colleges c ON c.aishe_code = h.aishe_code
        {"WHERE h.is_primary = 1" if primary_only else ""}
        ORDER BY c.state, c.district, h.college_name, h.is_primary DESC
        """
    ).fetchall()
    cols = ["aishe_code", "college_name", "district", "state", "x_handle", "x_url",
            "is_primary", "match_score", "found_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def print_status(conn: sqlite3.Connection) -> None:
    print("College X handle search stats:")
    for k, v in stats(conn).items():
        print(f"  {k:24} {v}")
    sample = conn.execute(
        "SELECT college_name, x_handle, match_score FROM college_x WHERE is_primary = 1 "
        "ORDER BY found_at DESC LIMIT 10"
    ).fetchall()
    if sample:
        print("\nRecent handles:")
        for r in sample:
            print(f"  @{r['x_handle']:18} {r['match_score']:.2f}  {r['college_name'][:60]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find college X (Twitter) handles via web search")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--config", type=Path, default=DEFAULT_SEARCH_CONFIG)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None, help="Only these states")
    parser.add_argument("--district", nargs="+", default=None, help="Only these districts")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--retry-empty", action="store_true",
                        help="Re-queue colleges whose earlier search returned 0 results")
    parser.add_argument("--export", type=Path, default=None, help="Export handles to CSV and exit")
    parser.add_argument("--primary-only", action="store_true",
                        help="With --export: one (best) handle per college")
    args = parser.parse_args()

    conn = connect(resolve_project_path(args.db))
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        print(f"Exported {export_handles(conn, path, args.primary_only)} rows -> {path}")
        return 0

    cfg = load_search_config(resolve_project_path(args.config))
    logger = setup_logging()
    added = import_colleges(conn, SOURCE_COLLEGES_DB)
    if added:
        logger.info("Imported %s colleges from %s", added, SOURCE_COLLEGES_DB)
    if args.retry_empty:
        logger.info("Re-queued %s colleges that had 0 search results", requeue_empty(conn))
    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 2)
    blocked_pause = float(cfg.get("blocked_pause_seconds") or 300)
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)
    logger.info("Query: %s | min score %.2f | workers %s",
                (cfg.get("query_templates") or ['site:x.com "{name}"'])[0],
                float(cfg.get("min_match_score", 0.6)), workers)
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones("College X search", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    done = found = 0
    started = time.time()

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: College X search",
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
                milestones.update(done, target, extra=f"X handles found this run: {found}")
                if done % progress_every == 0:
                    rate = done / max((time.time() - started) / 3600, 1e-6)
                    if not os.environ.get("NTFY_OUTER_WRAP"):
                        ntfy_notify(
                            f"College X search: {done}/{target}",
                            f"Progress: {done}/{target} | found {found}",
                            tags="chart_with_upwards_trend",
                        )
                    logger.info(
                        "Progress: %s/%s (%.1f%%) | found %s (%.0f%%) | %.0f colleges/hour | ~%.1f h left",
                        done, target, 100 * done / max(target, 1), found, 100 * found / done, rate,
                        (target - done) / rate if rate else 0,
                    )
            if blocked:
                logger.info("Search engine cooling down — pausing %.0f s", blocked_pause)
                time.sleep(blocked_pause)

    summary = stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s searched, %s with a handle", done, found)
    for key, value in summary.items():
        logger.info("  %-24s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    if done:
        send_notification(
            f"College X search finished: {found} handles from {done} colleges",
            f"This run: {done}/{target} colleges in {(time.time() - started) / 3600:.1f} h, "
            f"{found} with an X handle.\n\n" + "\n".join(f"{k}: {v}" for k, v in summary.items()),
            log=logger.info,
        )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: College X search",
            f"searched {done}, found {found}",
            tags="white_check_mark",
        )

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("College X search stopped with an error", f"{type(exc).__name__}: {exc}")
        raise
