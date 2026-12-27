"""Find Facebook pages of Indian colleges via web search (Yahoo, Yandex, Seznam).

For each college in the colleges table: searches without Google and without Bing.
Uses multiple search engines (Yahoo, Yandex, Seznam), extracts facebook.com page results,
scores each against the college name (result title + handle + location), and keeps the
best matches in college_facebook (resume-safe queue in facebook_search_queue).

Rate limiting:
When HTTP 429 is encountered, pauses for 10 minutes. If HTTP 429 occurs again after
10 minutes, pauses for 20 minutes.

Usage:
    python3 find_college_facebook.py                       # all pending colleges
    python3 find_college_facebook.py --state Maharashtra --limit 500
    python3 find_college_facebook.py --district Pune Kolkata
    python3 find_college_facebook.py --status
    python3 find_college_facebook.py --export output/college_facebook.csv
    python3 find_college_facebook.py --export output/college_facebook.db
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import project_paths  # noqa: F401 — puts project root on sys.path

from faculty_db import connect
from facebook_db import (
    claim_colleges,
    count_pending,
    finish_college,
    init_facebook_schema,
    facebook_stats,
    requeue_college,
    requeue_empty,
    save_pages,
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

DEFAULT_FACEBOOK_CONFIG = CONFIG_DIR / "facebook_config.json"
SUMMARY_WIDTH = 62

# facebook.com/<first path segment> values that are not college pages
_RESERVED = {
    "watch", "events", "event", "photo", "photo.php", "photos", "story.php", "permalink.php", "share",
    "sharer", "sharer.php", "login", "login.php", "help", "policies", "policy.php", "marketplace",
    "groups", "reel", "reels", "gaming", "privacy", "messages", "notifications", "settings",
    "pages", "people", "p", "pg", "ads", "advertising", "biz", "business", "support",
}

_PAGE_RE = re.compile(r"^[a-zA-Z0-9._\-]+$")

_INSTITUTION_WORDS = (
    "college", "institute", "university", "vidyalaya", "mahavidyalaya", "academy",
    "school", "polytechnic", "center", "centre", "campus", "institution", "iit", "nit", "iiit",
)
_INSTITUTION_RE = re.compile(r"\b(" + "|".join(_INSTITUTION_WORDS) + r")\b", re.IGNORECASE)

_STOP = {
    "college", "institute", "institutes", "institution", "institutions", "university",
    "vidyalaya", "mahavidyalaya", "academy", "school", "polytechnic", "engineering",
    "technology", "management", "studies", "science", "sciences", "arts", "commerce",
    "education", "medical", "pharmacy", "dental", "law", "research", "for", "and", "of",
    "the", "in", "at", "to", "a", "an", "s", "dr", "prof", "shri", "sri", "smt", "st",
    "saint", "govt", "government", "autonomous", "affiliated", "accredited", "approved",
    "state", "central", "national", "trust", "society", "society's", "mandal", "sanstha",
    "shikshan", "prasarini", "sabha", "samiti", "memorial", "campus",
}

_STATE_CODES = {
    "AP", "AR", "AS", "BR", "CG", "CH", "DD", "DL", "DN", "GA", "GJ", "HP", "HR",
    "JH", "JK", "KA", "KL", "LA", "LD", "MH", "ML", "MN", "MP", "MZ", "NL", "OD",
    "PB", "PY", "RJ", "SK", "TN", "TR", "TS", "UK", "UP", "WB",
}

_PLACE_ALIASES = (
    {"bombay", "mumbai"},
    {"calcutta", "kolkata"},
    {"madras", "chennai"},
    {"bangalore", "bengaluru"},
    {"poona", "pune"},
    {"orissa", "odisha"},
    {"baroda", "vadodara"},
    {"cochin", "kochi"},
    {"trivandrum", "thiruvananthapuram"},
    {"gurgaon", "gurugram"},
    {"pondicherry", "puducherry"},
)

# Global 429 tracker
_CONSECUTIVE_429 = 0


class RateLimit429Error(Exception):
    """Raised when any engine encounters HTTP 429 / Too Many Requests."""
    def __init__(self, engine: str, message: str):
        super().__init__(f"{engine}: {message}")
        self.engine = engine
        self.message = message


def clear_terminal() -> None:
    """Clear screen and scrollback buffer in macOS Terminal and Linux terminals to free memory."""
    try:
        if sys.stdout.isatty():
            # \033[3J clears scrollback buffer (frees terminal memory)
            # \033[H moves cursor to top
            # \033[2J clears visible screen
            sys.stdout.write("\033[3J\033[H\033[2J")
            sys.stdout.flush()
    except Exception:
        pass


class RollingConsoleHandler(logging.StreamHandler):
    """StreamHandler that clears terminal scrollback every 500 lines to prevent terminal memory bloat."""
    def __init__(self, stream=None, max_lines: int = 500, banner_fn=None):
        super().__init__(stream or sys.stdout)
        self.max_lines = max(1, int(max_lines))
        self.line_count = 0
        self.banner_fn = banner_fn

    def emit(self, record):
        super().emit(record)
        self.line_count += 1
        if self.line_count >= self.max_lines:
            self.refresh()

    def refresh(self):
        clear_terminal()
        self.line_count = 0
        if self.banner_fn:
            try:
                banner = self.banner_fn()
                if banner:
                    sys.stdout.write(banner + "\n")
                    sys.stdout.flush()
            except Exception:
                pass


def setup_logging(banner_fn=None) -> tuple[logging.Logger, RollingConsoleHandler]:
    ensure_dirs()
    logger = logging.getLogger("college_facebook")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    log_path = LOGS_DIR / f"college_facebook_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log"
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(file_handler)
    console_handler = RollingConsoleHandler(sys.stdout, max_lines=500, banner_fn=banner_fn)
    console_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(console_handler)
    logger.info("Log file: %s", log_path)
    return logger, console_handler


def start_prevent_sleep():
    """Keep Mac awake while scraping (no keyboard/mouse needed, lid can stay closed on AC power)."""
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


def clean_college_name(name: str, district: str = "") -> str:
    """AISHE name -> search name."""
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
    words = re.findall(r"[a-z0-9]+", college_name.lower())
    out = {"".join(w[0] for w in words), "".join(w[0] for w in words if w not in _STOP)}
    return {a for a in out if len(a) >= 3}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in _STOP and len(t) > 1]


def page_from_url(url: str, include_groups: bool = False) -> tuple[str, str]:
    """(page key, canonical URL) for a Facebook page link, else ('', '')."""
    parsed = urlparse(url or "")
    host = parsed.netloc.lower()
    if not (host == "facebook.com" or host.endswith(".facebook.com")):
        return "", ""
    parts = [unquote(p) for p in (parsed.path or "/").strip("/").split("/") if p]
    if not parts:
        return "", ""
    first = parts[0].lower()
    if first == "profile.php":
        page_id = (parse_qs(parsed.query).get("id") or [""])[0]
        if page_id.isdigit():
            return f"profile.php?id={page_id}", f"https://www.facebook.com/profile.php?id={page_id}"
        return "", ""
    if first in {"pages", "people"} and len(parts) >= 3 and parts[2].isdigit():
        key = f"{first}/{parts[1]}/{parts[2]}"
        return key, f"https://www.facebook.com/{key}/"
    if first in {"p", "pg"} and len(parts) >= 2 and _PAGE_RE.match(parts[1]):
        return parts[1], f"https://www.facebook.com/{parts[1]}/"
    if first == "groups" and include_groups and len(parts) >= 2:
        key = f"groups/{parts[1]}"
        return key, f"https://www.facebook.com/{key}/"
    if first in _RESERVED or not _PAGE_RE.match(parts[0]):
        return "", ""
    return parts[0], f"https://www.facebook.com/{parts[0]}/"


def page_name_and_place(title: str) -> tuple[str, str]:
    """Result title -> (page name, city/state suffix)."""
    text = re.sub(r"\s*[-|•]\s*Facebook.*$", "", title, flags=re.IGNORECASE).strip()
    text = re.sub(r"\s*\|\s*Home\s*$", "", text, flags=re.IGNORECASE).strip()
    name, _, place = text.partition(" | ")
    return name.strip(), place.strip()


def _place_words(text: str) -> set[str]:
    words = set(_tokens(text)) | {(text or "").strip().lower()}
    for group in _PLACE_ALIASES:
        if words & group:
            words |= group
    return words


def place_factor(place: str, district: str, state: str) -> float:
    if not place:
        return 1.0
    page_place = _place_words(place)
    college_place = _place_words(district) | _place_words(state)
    return 1.0 if page_place & college_place else 0.55


def match_score(college_name: str, page: str, name: str, district: str = "") -> float:
    words = _tokens(college_name)
    if not words:
        return 0.0
    distinct = [w for w in words if w not in _STOP]
    flat_page = re.sub(r"[^a-z0-9]", "", page.lower())
    target_text = f"{page.lower()} {name.lower()}"

    def found(w: str) -> bool:
        return w in target_text or (len(w) >= 4 and w in flat_page)

    all_share = sum(found(w) for w in words) / len(words)
    acronym_hit = any(acr in flat_page for acr in _acronyms(college_name))
    if acronym_hit:
        return round(max(0.7, 0.7 + 0.3 * all_share), 2)
    if distinct:
        distinct_share = sum(found(w) for w in distinct) / len(distinct)
        if distinct_share == 0:
            return round(0.3 * all_share, 2)
        return round(0.7 * distinct_share + 0.3 * all_share, 2)
    place = (district or "").lower()
    in_place = bool(place) and (place in (name or "").lower() or place.replace(" ", "") in flat_page)
    return round(all_share * (1.0 if in_place else 0.5), 2)


def execute_search(engine: str, query: str, max_results: int = 10) -> list[dict]:
    """Execute search using non-Google, non-Bing engines (Yahoo, Yandex, Seznam, etc.)."""
    engine_lower = (engine or "").strip().lower()
    if engine_lower in ("google", "bing"):
        raise ValueError(f"Search engine '{engine}' is forbidden per user instruction.")

    try:
        if engine_lower == "seznam":
            return multi_search._search_seznam(query, max_results=max_results, region=None)
        elif engine_lower in ("yahoo", "yandex", "mojeek", "duckduckgo", "startpage"):
            from ddgs import DDGS
            rows = list(DDGS(timeout=15).text(query, backend=engine_lower, max_results=max_results) or [])
            return [
                {"url": (r.get("href") or "").strip(), "title": (r.get("title") or "").strip()}
                for r in rows
            ]
        else:
            from ddgs import DDGS
            rows = list(DDGS(timeout=15).text(query, backend=engine_lower, max_results=max_results) or [])
            return [
                {"url": (r.get("href") or "").strip(), "title": (r.get("title") or "").strip()}
                for r in rows
            ]
    except Exception as exc:
        err_msg = str(exc)
        if "429" in err_msg or "too many requests" in err_msg.lower() or "ratelimit" in err_msg.lower():
            raise RateLimit429Error(engine=engine_lower, message=err_msg) from exc
        return []


def handle_429_pause(engine_name: str, logger: logging.Logger) -> None:
    """When HTTP 429 is received: pause 10 minutes (600s).

    If after 10 minutes it occurs again consecutively: pause 20 minutes (1200s).
    """
    global _CONSECUTIVE_429
    _CONSECUTIVE_429 += 1
    if _CONSECUTIVE_429 == 1:
        pause_seconds = 600  # 10 minutes
        logger.warning(
            "[RateLimit 429] Received HTTP 429 from '%s'. Pausing for 10 minutes (600s)...",
            engine_name,
        )
    else:
        pause_seconds = 1200  # 20 minutes
        logger.warning(
            "[RateLimit 429] Consecutive HTTP 429 from '%s' (strike #%d). Pausing for 20 minutes (1200s)...",
            engine_name,
            _CONSECUTIVE_429,
        )
    time.sleep(pause_seconds)


def reset_429_counter() -> None:
    global _CONSECUTIVE_429
    _CONSECUTIVE_429 = 0


def search_one_college(college: sqlite3.Row, cfg: dict[str, Any], logger: logging.Logger) -> dict[str, Any]:
    district, state = college["district"] or "", college["state"] or ""
    name = clean_college_name(college["name"], district)
    min_score = float(cfg.get("min_match_score", 0.6))
    include_groups = bool(cfg.get("include_groups", False))
    engines = list(cfg.get("engines") or ["yahoo", "yandex", "seznam"])
    # Strictly filter out Google and Bing
    engines = [e for e in engines if e.lower() not in ("google", "bing")]
    if not engines:
        engines = ["yahoo", "yandex", "seznam"]

    results, best = 0, {}
    query_templates = cfg.get("query_templates") or [
        '"{name}" facebook',
        'site:facebook.com "{name}"'
    ]

    for template in query_templates:
        query = template.format(name=name, district=district, state=state)
        for engine in engines:
            try:
                hits = execute_search(engine, query, max_results=int(cfg.get("max_results", 10)))
                reset_429_counter()
            except RateLimit429Error as err:
                handle_429_pause(err.engine, logger)
                # Retry once after pause
                try:
                    hits = execute_search(engine, query, max_results=int(cfg.get("max_results", 10)))
                    reset_429_counter()
                except RateLimit429Error as err2:
                    handle_429_pause(err2.engine, logger)
                    return {"college": college, "blocked": str(err2), "pages": [], "results": 0}
            except Exception as exc:
                continue

            results += len(hits)
            for hit in hits:
                page, url = page_from_url(hit["url"], include_groups)
                if not page:
                    continue
                title = hit.get("title") or ""
                page_name, place = page_name_and_place(title)
                score = round(match_score(name, page, page_name, district) * place_factor(place, district, state), 2)
                key = page.lower()
                if score >= min_score and score > best.get(key, {}).get("score", -1):
                    best[key] = {
                        "handle": page,
                        "url": url,
                        "score": score,
                        "query": query,
                        "title": title[:200],
                    }

            if best:
                break  # If this engine found high-quality results, proceed
        if best:
            break

    pages = sorted(best.values(), key=lambda p: p["score"], reverse=True)
    if pages:
        # Save ONLY the single best match
        pages = [pages[0]]

    return {"college": college, "pages": pages, "results": results}


def export_pages(conn: sqlite3.Connection, path: Path, primary_only: bool = True) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    where = "WHERE i.is_primary = 1" if primary_only else ""
    cursor = conn.execute(
        f"""
        SELECT i.aishe_code, i.college_name, c.district, c.state,
               i.facebook_page, i.facebook_url, i.match_score, i.is_primary, i.found_at
        FROM college_facebook i JOIN colleges c ON c.aishe_code = i.aishe_code
        {where}
        ORDER BY c.state, c.district, i.college_name, i.match_score DESC
        """
    )
    cols = [d[0] for d in cursor.description]
    rows = cursor.fetchall()
    if path.suffix.lower() == ".db":
        if path.exists():
            path.unlink()
        out = sqlite3.connect(str(path))
        out.execute(
            """
            CREATE TABLE college_facebook (
                aishe_code TEXT PRIMARY KEY,
                college_name TEXT,
                district TEXT,
                state TEXT,
                facebook_page TEXT,
                facebook_url TEXT,
                match_score REAL,
                is_primary INTEGER,
                found_at TEXT
            )
            """
        )
        out.executemany(
            f"INSERT INTO college_facebook VALUES ({','.join('?' * len(cols))})",
            [tuple(r) for r in rows],
        )
        out.commit()
        out.close()
    else:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
    return len(rows)


def print_status(conn: sqlite3.Connection) -> None:
    s = facebook_stats(conn)
    print("Facebook page search stats:")
    for k, v in s.items():
        print(f"  {k:<24} {v}")
    print("\nRecent pages:")
    for r in conn.execute(
        """
        SELECT college_name, facebook_page, match_score FROM college_facebook
        ORDER BY found_at DESC LIMIT 10
        """
    ):
        print(f"  {r[1]:<30} {r[2]:.2f}  {r[0]}")


def load_facebook_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default=None)
    parser.add_argument("--config", default=None)
    parser.add_argument("--limit", type=int, default=None, help="Colleges this run (0 = all pending)")
    parser.add_argument("--state", nargs="+", default=None, help="Only these states")
    parser.add_argument("--district", nargs="+", default=None, help="Only these districts")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--retry-empty", action="store_true", help="Re-queue colleges whose earlier search returned 0 results")
    parser.add_argument("--export", default=None, help="Export pages to CSV / SQLite and exit")
    parser.add_argument("--primary-only", action="store_true", help="With --export: one (best) page per college")
    args = parser.parse_args()

    cfg = load_facebook_config(resolve_project_path(args.config or DEFAULT_FACEBOOK_CONFIG))
    db_path = resolve_db_path(args.db or cfg.get("db_path"))
    conn = connect(db_path)
    init_facebook_schema(conn)

    if args.status:
        print_status(conn)
        conn.close()
        return 0

    if args.export:
        out_path = resolve_project_path(args.export)
        n = export_pages(conn, out_path, primary_only=args.primary_only or True)
        print(f"Exported {n} rows -> {out_path}")
        conn.close()
        return 0

    if args.retry_empty:
        n = requeue_empty(conn)
        print(f"Re-queued {n} colleges that had 0 results.")
        conn.close()
        return 0

    logger, console_handler = setup_logging()
    caffeinate_proc = start_prevent_sleep()
    if caffeinate_proc is not None:
        logger.info("macOS sleep prevention active (caffeinate -dims -w %s)", os.getpid())
    limit = args.limit if args.limit is not None else int(cfg.get("batch") or 0)
    workers = args.workers or int(cfg.get("workers") or 2)
    pending = count_pending(conn, args.state, args.district)
    target = min(limit, pending) if limit else pending
    progress_every = int(cfg.get("progress_every") or 1000)

    done = found = 0
    started = time.time()
    logger.info(
        "Engines: %s (No Google, No Bing) | workers %s | min score %.2f | Terminal refresh every 500 lines",
        cfg.get("engines") or ["yahoo", "yandex", "seznam"],
        workers,
        float(cfg.get("min_match_score", 0.6)),
    )
    logger.info("This run: %s colleges (%s pending for this filter)", target, pending)
    milestones = Milestones("College Facebook search", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    console_handler.banner_fn = lambda: (
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] === India Colleges Facebook Scraper | "
        f"{done}/{target} processed ({100 * done / max(target, 1):.1f}%) | found: {found} (Terminal cleared after 500 lines) ==="
    )

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: College Facebook search",
            f"This run: {target} | ntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )
    try:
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
                    pages = res["pages"]
                    done += 1
                    serial = f"[{done}/{target} {100 * done / max(target, 1):.1f}%]"
                    if pages:
                        save_pages(conn, college["aishe_code"], college["name"], pages)
                        found += 1
                        logger.info(
                            "%s FOUND  %-55s -> %s",
                            serial,
                            college["name"][:55],
                            ", ".join(f"{p['handle']} ({p['score']:.2f})" for p in pages),
                        )
                    else:
                        logger.info("%s none   %-55s (%s results)", serial, college["name"][:55], res["results"])
                    finish_college(conn, college["aishe_code"], "found" if pages else "none", res["results"])
                    milestones.update(done, target, extra=f"Facebook pages found this run: {found}")
                    if done % progress_every == 0:
                        rate = done / max((time.time() - started) / 3600, 1e-6)
                        logger.info(
                            "Progress: %s/%s (%.1f%%) | found %s (%.0f%%) | %.0f colleges/hour | ~%.1f h left",
                            done,
                            target,
                            100 * done / max(target, 1),
                            found,
                            100 * found / done,
                            rate,
                            (target - done) / rate if rate else 0,
                        )
                        if not os.environ.get("NTFY_OUTER_WRAP"):
                            ntfy_notify(
                                f"College Facebook search: {done}/{target}",
                                f"Progress: {done}/{target} | found {found}",
                                tags="chart_with_upwards_trend",
                            )
                if blocked:
                    time.sleep(10)

        summary = facebook_stats(conn)
        logger.info("")
        logger.info("=" * SUMMARY_WIDTH)
        logger.info("SUMMARY | this run: %s searched, %s with a page", done, found)
        for key, value in summary.items():
            logger.info("  %-24s %s", f"{key}:", value)
        logger.info("=" * SUMMARY_WIDTH)
        conn.close()
        if done:
            send_notification(
                f"College Facebook search finished: {found} pages from {done} colleges",
                f"This run: {done}/{target} colleges in {(time.time() - started) / 3600:.1f} h, "
                f"{found} with a Facebook page.\n\n" + "\n".join(f"{k}: {v}" for k, v in summary.items()),
                log=logger.info,
            )
        if not os.environ.get("NTFY_OUTER_WRAP"):
            ntfy_notify(
                "Finished: College Facebook search",
                f"searched {done}, found {found}",
                tags="white_check_mark",
            )
        return 0
    finally:
        stop_prevent_sleep(caffeinate_proc)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        logging.getLogger("college_facebook").error("Fatal error: %s", exc, exc_info=True)
        raise
