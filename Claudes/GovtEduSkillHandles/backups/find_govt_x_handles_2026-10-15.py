"""Find X (Twitter) handles of Indian government education / skills bodies and officers.

Runs the search list in config/search_config.json (national queries + per-state
templates) through Jobs/multi_search.py (Bing; no Google). From every result it keeps
  - the account that posted (x.com/<handle>/status/...), and
  - accounts @mentioned in the result title / snippet,
labelled official / person / media plus education / skill / IAS flags.
Resumable: each query is searched once (search_queries table).

    python3 find_govt_x_handles.py                 # all pending queries
    python3 find_govt_x_handles.py --limit 20
    python3 find_govt_x_handles.py --group national
    python3 find_govt_x_handles.py --status
    python3 find_govt_x_handles.py --export output/govt_x_handles.csv
    python3 find_govt_x_handles.py --export output/govt_x_handles.csv --category official person
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import project_paths  # noqa: F401 — puts project root + Jobs/ on sys.path

import multi_search
from email_notify import Milestones, send_notification
from handles_db import connect, fail_query, finish_query, pending_queries, queue_queries, save_handle, stats
from multi_search import SearchBlocked
from project_paths import DEFAULT_DB, DEFAULT_SEARCH_CONFIG, LOGS_DIR, ensure_dirs, resolve_project_path

SUMMARY_WIDTH = 62
_X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
# x.com/<first path segment> values that are not accounts
_RESERVED = {
    "i", "home", "explore", "search", "hashtag", "intent", "share", "settings", "login", "signup",
    "tos", "privacy", "notifications", "messages", "compose", "about", "download", "jobs", "en",
    "account", "logout", "help", "x", "twitter",
}
_HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{2,15}$")
_MENTION_RE = re.compile(r"(?<![\w@.])@([A-Za-z0-9_]{2,15})\b")
_MEDIA_RE = re.compile(
    r"news|media|times|today|bureaucrat|whisper|observ|\blive\b|\btv\b|daily|journal|report|"
    r"herald|tribune|chronicle|express|gazette|corridor|insider|samachar|khabar|patrika|bulletin|"
    r"\bpost\b|magazine|press\b|updates?\b",
    re.IGNORECASE,
)
_OFFICIAL_RE = re.compile(
    r"ministry|min(?:istry)?of|ofindia\b|hqrs?\b|^mo[a-z]{2,6}(india|goi)?$|dept|department|govt|\bgov\b|_gov|gov_|goi|"
    r"directorate|council|commission|board|mission|authority|corporation|secretariat|office|official|"
    r"ugc|aicte|ncert|ncvet|nsdc|msde|dget|\bdgt\b|nielit|nios|cbse|skillindia|skill_india|pib|cmo|"
    r"collector|\bdm\b|university|samagra|shiksha|\bscert\b|\bsdm\b|\bssdm\b",
    re.IGNORECASE,
)
_EDU_RE = re.compile(
    r"educat|\bedu|school|college|universit|ugc|aicte|ncert|cbse|scert|higher|technical|learning|"
    r"samagra|shiksha|vidya|student|teacher|academic|\bnep\b",
    re.IGNORECASE,
)
_SKILL_RE = re.compile(
    r"skill|kaushal|nsdc|msde|ncvet|\bdgt\b|\biti\b|apprentice|livelihood|employment|vocational|"
    r"entrepreneur|training",
    re.IGNORECASE,
)
_IAS_RE = re.compile(r"\bIAS\b")


def load_search_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def setup_logging() -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"x_handles_{stamp}.log"
    logger = logging.getLogger("govt_x_handles")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def build_queries(cfg: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = [(q, "national", "") for q in cfg.get("national_queries") or []]
    for group, template in (cfg.get("state_query_templates") or {}).items():
        for state in cfg.get("states") or []:
            out.append((template.format(state=state), group, state))
    return out


def handle_from_url(url: str) -> str:
    parsed = urlparse(url or "")
    if parsed.netloc.lower() not in _X_HOSTS:
        return ""
    first = (parsed.path or "/").strip("/").split("/", 1)[0]
    if not first or first.lower() in _RESERVED or not _HANDLE_RE.match(first):
        return ""
    return first


def display_name_for(handle: str, title: str, snippet: str) -> str:
    """'Ministry of Education on X: "..."' or 'Ranjit Singh Deol (@RanjitSDeol) / X'."""
    m = re.search(rf"([^.\"(|·]{{2,60}}?)\s*\(@{re.escape(handle)}\)", f"{title} {snippet}", re.IGNORECASE)
    if m:
        return m.group(1).strip(" -:")
    m = re.match(r"(.{2,60}?) on X\s*:", title or "")
    return m.group(1).strip() if m else ""


def classify(handle: str, name: str, context: str) -> dict[str, Any]:
    label = f"{handle} {name}"
    if _MEDIA_RE.search(label):
        category = "media"
    elif _OFFICIAL_RE.search(label):
        category = "official"
    else:
        category = "person"
    return {
        "category": category,
        "is_education": int(bool(_EDU_RE.search(label) or _EDU_RE.search(context))),
        "is_skill": int(bool(_SKILL_RE.search(label) or _SKILL_RE.search(context))),
        "is_ias": int(bool(_IAS_RE.search(context))) if category == "person" else 0,
    }


def handles_from_hit(hit: dict[str, Any]) -> list[dict[str, Any]]:
    title, snippet = hit.get("title") or "", hit.get("snippet") or ""
    context = f"{title} {snippet}"
    out, seen = [], set()
    author = handle_from_url(hit["url"])
    if author:
        name = display_name_for(author, title, snippet)
        out.append({"handle": author, "source": "author", "display_name": name, "url": hit["url"],
                    "text": context, **classify(author, name, context)})
        seen.add(author.lower())
    for m in _MENTION_RE.finditer(context):
        handle = m.group(1)
        if handle.lower() in seen or handle.lower() in _RESERVED:
            continue
        seen.add(handle.lower())
        name = display_name_for(handle, title, snippet)
        out.append({"handle": handle, "source": "mention", "display_name": name, "url": hit["url"],
                    "text": context, **classify(handle, name, context)})
    return out


def export_handles(conn, path: Path, categories: list[str] | None) -> int:
    where = f"WHERE category IN ({','.join('?' * len(categories))})" if categories else ""
    rows = conn.execute(
        f"""
        SELECT handle, display_name, category, is_education, is_skill, is_ias, hits, state,
               profile_url, sample_text, found_at
        FROM x_handles {where}
        ORDER BY CASE category WHEN 'official' THEN 0 WHEN 'person' THEN 1 ELSE 2 END, hits DESC
        """,
        categories or [],
    ).fetchall()
    cols = ["handle", "display_name", "category", "is_education", "is_skill", "is_ias", "hits", "state",
            "profile_url", "sample_text", "found_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def print_status(conn) -> None:
    print("Govt education / skills X handles:")
    for k, v in stats(conn).items():
        print(f"  {k:22} {v}")
    top = conn.execute(
        "SELECT handle, display_name, category, hits FROM x_handles WHERE category != 'media' "
        "ORDER BY hits DESC LIMIT 15"
    ).fetchall()
    if top:
        print("\nMost seen (non-media):")
        for r in top:
            print(f"  @{r['handle']:16} {r['category']:9} x{r['hits']:<3} {(r['display_name'] or '')[:45]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find X handles of govt education / skills bodies and officers")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--config", type=Path, default=DEFAULT_SEARCH_CONFIG)
    parser.add_argument("--limit", type=int, default=0, help="Queries this run (0 = all pending)")
    parser.add_argument("--group", nargs="+", default=None,
                        help="Only these query groups (national, higher_education, skill_development, ...)")
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--export", type=Path, default=None, help="Export handles to CSV and exit")
    parser.add_argument("--category", nargs="+", default=None,
                        help="With --export: only these categories (official person media)")
    args = parser.parse_args()

    conn = connect(resolve_project_path(args.db))
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        print(f"Exported {export_handles(conn, path, args.category)} handles -> {path}")
        return 0

    cfg = load_search_config(resolve_project_path(args.config))
    logger = setup_logging()
    added = queue_queries(conn, build_queries(cfg))
    if added:
        logger.info("Queued %s new search queries", added)
    queries = pending_queries(conn, args.group)
    if args.limit:
        queries = queries[: args.limit]
    target = len(queries)
    engines = tuple(cfg.get("engines") or ()) or None
    max_results = int(cfg.get("max_results", 20))
    logger.info("This run: %s queries | engines %s", target, ", ".join(engines or ("default",)))
    milestones = Milestones("Govt X handle search", cfg.get("notify_milestones") or [50, 75], log=logger.info)

    done = new_total = 0
    started = time.time()
    for q in queries:
        try:
            hits = multi_search.search(q["query"], max_results=max_results, engines=engines,
                                       log=lambda m: logger.debug(m))
        except SearchBlocked as exc:
            fail_query(conn, q["id"], f"blocked: {exc}")
            logger.info("Search engine paused too long — stopping; run again later to continue.")
            break
        new = 0
        for hit in hits:
            for h in handles_from_hit(hit):
                new += save_handle(conn, h, q["id"], q["state"] or "")
        finish_query(conn, q["id"], len(hits), new)
        done += 1
        new_total += new
        logger.info("[%s/%s %.0f%%] %2s results, %2s new handles | %s",
                    done, target, 100 * done / max(target, 1), len(hits), new, q["query"])
        milestones.update(done, target, extra=f"New handles this run: {new_total}")

    summary = stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s queries, %s new handles", done, new_total)
    for key, value in summary.items():
        logger.info("  %-22s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    if done:
        send_notification(
            f"Govt X handle search finished: {new_total} new handles from {done} queries",
            f"This run: {done}/{target} queries in {(time.time() - started) / 3600:.1f} h, "
            f"{new_total} new handles.\n\n" + "\n".join(f"{k}: {v}" for k, v in summary.items()),
            log=logger.info,
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("Govt X handle search stopped with an error", f"{type(exc).__name__}: {exc}")
        raise
