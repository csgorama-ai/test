#!/usr/bin/env python3
"""Content-based LinkedIn hiring search — cycle through keyword sets.

Opens search engines directly (Chrome). Cycles and keywords live in
role_search_queries.json. By default each run executes the *next* enabled
cycle and advances the cursor (rotation). Use --all-cycles to run every
enabled cycle in one go.

No date-range filter (approx post date still recorded when available).

Usage:
  .../python -u roles/scrape_hiring_by_role.py --dry-run
  .../python -u roles/scrape_hiring_by_role.py --headed
  .../python -u roles/scrape_hiring_by_role.py --cycle project_manager --headed
  .../python -u roles/scrape_hiring_by_role.py --all-cycles --headed
  .../python -u roles/scrape_hiring_by_role.py --smoke
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
DATA = DIR / "data"
QUERIES_JSON = DIR / "role_search_queries.json"
STATE_JSON = DATA / "role_scrape_state.json"
POSTS_JSON = DATA / "role_scraped_posts.json"

sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "profiles"))
import scrape_hiring_posts as base  # noqa: E402
from run_log import start_run_log  # noqa: E402
from summary_table import print_summary  # noqa: E402

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001

    def ntfy_notify(*_a, **_k):
        return False


def _ntfy(title: str, message: str = "", *, tags: str = "") -> None:
    if os.environ.get("NTFY_OUTER_WRAP"):
        return
    ntfy_notify(title, message, tags=tags)

# Role search is low-volume: stretch cool-offs beyond the profile-scrape defaults.
ROLE_PAUSE_BETWEEN_QUERIES = (40.0, 75.0)
ROLE_PAUSE_BETWEEN_ENGINES = (30.0, 60.0)
ROLE_PAUSE_BETWEEN_CYCLES = (60.0, 120.0)

HIRING_RE = re.compile(
    r"hir(e|ing)|we['’]?re hiring|we are hiring|looking for|join our|vacanc",
    re.I,
)


def load_config() -> dict:
    if not QUERIES_JSON.is_file():
        raise SystemExit(f"Missing {QUERIES_JSON}")
    data = json.loads(QUERIES_JSON.read_text(encoding="utf-8"))
    if not (data.get("cycles") or data.get("queries")):
        raise SystemExit(f"No cycles/queries in {QUERIES_JSON.name}")
    return data


def load_state() -> dict:
    if STATE_JSON.is_file():
        return json.loads(STATE_JSON.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    STATE_JSON.write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_posts() -> list[dict]:
    if POSTS_JSON.is_file():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return []


def save_posts(posts: list[dict]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    POSTS_JSON.write_text(json.dumps(posts, indent=2), encoding="utf-8")


def enabled_cycles(cfg: dict) -> list[dict]:
    """Normalize cycles from new JSON (or legacy flat queries)."""
    cycles = cfg.get("cycles")
    if isinstance(cycles, list) and cycles:
        out = []
        for c in cycles:
            if not c.get("enabled", True):
                continue
            kws = [str(k).strip() for k in (c.get("keywords") or []) if str(k).strip()]
            if not kws and c.get("q"):
                # allow a cycle that only has an explicit query
                kws = []
            out.append(
                {
                    "id": c.get("id") or "cycle",
                    "label": c.get("label") or c.get("id") or "cycle",
                    "keywords": kws,
                    "templates": c.get("templates"),
                    "queries_explicit": c.get("queries") or ([c["q"]] if c.get("q") else []),
                }
            )
        return out

    # Legacy flat queries[] → one cycle per enabled row
    out = []
    for row in cfg.get("queries") or []:
        if not row.get("enabled", True):
            continue
        q = (row.get("q") or "").strip()
        if not q:
            continue
        out.append(
            {
                "id": row.get("id") or q[:40],
                "label": row.get("id") or q[:40],
                "keywords": [],
                "templates": None,
                "queries_explicit": [q],
            }
        )
    return out


def build_cycle_queries(cfg: dict, cycle: dict) -> list[dict]:
    """Return [{id, q, keywords}] for one cycle.

    Default shape: site:linkedin.com/posts \"{keyword}\" hiring
    (role + the word hiring — no alternate hiring phrases).
    """
    templates = cycle.get("templates") or cfg.get("query_templates") or [
        'site:linkedin.com/posts "{keyword}" hiring',
    ]
    rows: list[dict] = []
    for eq in cycle.get("queries_explicit") or []:
        rows.append(
            {
                "id": f"{cycle['id']}::explicit",
                "q": eq,
                "keywords": list(cycle.get("keywords") or []),
            }
        )
    for kw in cycle.get("keywords") or []:
        for ti, tmpl in enumerate(templates):
            q = tmpl.format(keyword=kw)
            rows.append(
                {
                    "id": f"{cycle['id']}::t{ti}::{kw.replace(' ', '_')}",
                    "q": q,
                    "keywords": [kw],
                }
            )
    # de-dupe identical q strings
    seen: set[str] = set()
    uniq = []
    for r in rows:
        if r["q"] in seen:
            continue
        seen.add(r["q"])
        uniq.append(r)
    return uniq


def pick_cycles_for_run(
    cycles: list[dict],
    *,
    cycle_id: str | None,
    all_cycles: bool,
    smoke: bool,
) -> tuple[list[dict], int | None]:
    """Return (cycles_to_run, next_index_to_store)."""
    if not cycles:
        raise SystemExit(f"No enabled cycles in {QUERIES_JSON.name}")
    if cycle_id:
        chosen = [c for c in cycles if c["id"] == cycle_id]
        if not chosen:
            ids = ", ".join(c["id"] for c in cycles)
            raise SystemExit(f"Unknown cycle id {cycle_id!r}. Enabled: {ids}")
        idx = next(i for i, c in enumerate(cycles) if c["id"] == cycle_id)
        return chosen, (idx + 1) % len(cycles)
    if all_cycles:
        return cycles, 0
    # Rotate: one cycle per run
    state = load_state()
    idx = int(state.get("next_cycle_index") or 0) % len(cycles)
    if smoke:
        return [cycles[idx]], (idx + 1) % len(cycles)
    return [cycles[idx]], (idx + 1) % len(cycles)


def keyword_match_re(keywords: list[str]) -> re.Pattern[str]:
    if not keywords:
        # fallback broad role matcher
        return re.compile(
            r"program(?:me)?\s+manager|project\s+manager",
            re.I,
        )
    parts = [re.escape(k) for k in keywords]
    return re.compile("|".join(parts), re.I)


def keep_hit(
    hit: dict,
    role_re: re.Pattern[str],
    *,
    require_email_in_snippet: bool = False,
) -> bool:
    title = hit.get("title") or ""
    snippet = hit.get("snippet") or ""
    blob = f"{title} {snippet} {hit.get('url') or ''}"
    if not base.POST_PATH_RE.search(hit.get("url") or ""):
        return False
    if not HIRING_RE.search(blob):
        return False
    if not role_re.search(blob):
        return False
    # Optional: engines almost never put emails in snippets (LinkedIn body
    # is poorly indexed). Prefer enrich_posts_linkedin.py for emails.
    if require_email_in_snippet and not base.extract_emails(f"{title}\n{snippet}"):
        return False
    return True


def poster_slug_from_url(url: str) -> str | None:
    m = re.search(r"linkedin\.com/posts/([^/_?#]+)", url or "", re.I)
    return m.group(1).lower() if m else None


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Cycle-based LinkedIn hiring post search (direct engines)"
    )
    ap.add_argument("--dry-run", action="store_true", help="Print plan only")
    ap.add_argument(
        "--smoke",
        action="store_true",
        help="One cycle, first query, Brave only",
    )
    ap.add_argument("--headed", action="store_true", help="Show Chrome window")
    ap.add_argument(
        "--engine",
        help="Force a single engine (brave|yahoo|yandex|google|bing|duckduckgo)",
    )
    ap.add_argument(
        "--include-hard-engines",
        action="store_true",
        help="Also try Google/Bing/DuckDuckGo (often hard captcha or junk SERP)",
    )
    ap.add_argument(
        "--require-email-in-snippet",
        action="store_true",
        help="Only keep hits whose SERP title/snippet already shows an email (usually yields ~0)",
    )
    ap.add_argument(
        "--cycle",
        help="Run this cycle id only (from role_search_queries.json)",
    )
    ap.add_argument(
        "--all-cycles",
        action="store_true",
        help="Run every enabled cycle in this execution",
    )
    args = ap.parse_args()
    start_run_log(DATA, prefix="role_scrape")

    base._HEADED = bool(args.headed)
    base.PAUSE_BETWEEN_QUERIES_MIN, base.PAUSE_BETWEEN_QUERIES_MAX = (
        ROLE_PAUSE_BETWEEN_QUERIES
    )
    base.PAUSE_BETWEEN_ENGINES_MIN, base.PAUSE_BETWEEN_ENGINES_MAX = (
        ROLE_PAUSE_BETWEEN_ENGINES
    )

    cfg = load_config()
    cycles = enabled_cycles(cfg)
    to_run, next_idx = pick_cycles_for_run(
        cycles,
        cycle_id=args.cycle,
        all_cycles=bool(args.all_cycles),
        smoke=bool(args.smoke),
    )

    engines = list(base.ENGINES)
    if args.include_hard_engines:
        engines = list(base.ENGINES) + list(base.ENGINES_OPTIONAL_HARD)
    if args.engine:
        engines = [args.engine.strip().lower()]
    if args.smoke:
        engines = ["brave"]

    print()
    print("=" * 60)
    print("ANNOUNCEMENT: Role search is now cycle-based.")
    print("  Each cycle has its own keywords in role_search_queries.json.")
    print("  Default: one cycle per run, then rotate to the next.")
    print("  Use --all-cycles for every enabled cycle, or --cycle <id>.")
    print("=" * 60)
    print()
    print(f"Mode: {'DRY-RUN' if args.dry_run else ('SMOKE' if args.smoke else 'FULL')}")
    print("Date filter: OFF")
    print(
        "SERP email filter: "
        + (
            "ON (snippet must show email)"
            if args.require_email_in_snippet
            else "OFF (emails come from LinkedIn enrich later)"
        )
    )
    print(f"Engines: {', '.join(engines)}")
    print(f"Query file: {QUERIES_JSON.name}")
    print(f"Enabled cycles total: {len(cycles)}")
    print("This run:")
    plan_rows = []
    for c in to_run:
        qs = build_cycle_queries(cfg, c)
        if args.smoke:
            qs = qs[:1]
        print(f"  • [{c['id']}] {c['label']} — keywords={c['keywords'] or '(explicit)'}")
        for q in qs:
            print(f"      - {q['q']}")
        plan_rows.append((c["id"], len(qs)))

    if args.dry_run:
        print_summary(
            "ROLE CYCLE PLAN",
            [
                ("Cycles this run", len(to_run)),
                ("Cycle ids", ", ".join(c["id"] for c in to_run)),
                ("Queries total", sum(n for _, n in plan_rows)),
                ("Next cycle index", next_idx if next_idx is not None else ""),
                ("Engines", ", ".join(engines)),
            ],
            note="Edit roles/role_search_queries.json to add/reorder cycles. "
            "Default run = next cycle only; --all-cycles = every enabled cycle.",
        )
        return

    _ntfy(
        "Started: Role hiring search",
        "Cycles: "
        + ", ".join(c["id"] for c in to_run)
        + f"\nEngines: {', '.join(engines)}",
        tags="hourglass_flowing_sand",
    )

    orig_engines = base.ENGINES
    base.ENGINES = tuple(engines)  # type: ignore[misc]

    existing = load_posts()
    by_url = {(p.get("url") or "").lower(): p for p in existing if p.get("url")}
    new_count = 0
    scanned = 0
    kept = 0
    cycles_done: list[str] = []
    queries_done: list[str] = []

    try:
        for ci, cycle in enumerate(to_run):
            if ci:
                base.cool_off(
                    *ROLE_PAUSE_BETWEEN_CYCLES,
                    f"between cycles (before {cycle['id']})",
                )
            qs = build_cycle_queries(cfg, cycle)
            if args.smoke:
                qs = qs[:1]
            role_re = keyword_match_re(list(cycle.get("keywords") or []))
            print(f"\n######## CYCLE [{cycle['id']}] {cycle['label']} ########")
            cycles_done.append(cycle["id"])

            for qi, row in enumerate(qs):
                q = row["q"]
                if qi:
                    base.cool_off(*ROLE_PAUSE_BETWEEN_QUERIES, "between queries")
                print(f"\n=== Q{qi+1}/{len(qs)} [{row['id']}] ===\n  {q}")
                queries_done.append(row["id"])
                hits = base.search_direct(q, slug="")
                skipped_no_email = 0
                for hit in hits:
                    if not keep_hit(
                        hit,
                        role_re,
                        require_email_in_snippet=bool(args.require_email_in_snippet),
                    ):
                        blob0 = f"{hit.get('title') or ''} {hit.get('snippet') or ''}"
                        if (
                            args.require_email_in_snippet
                            and base.POST_PATH_RE.search(hit.get("url") or "")
                            and not base.extract_emails(blob0)
                        ):
                            skipped_no_email += 1
                        continue
                    url = hit["url"]
                    key = url.lower()
                    scanned += 1
                    post_day = base.approx_post_date(url)
                    kept += 1
                    kws = row.get("keywords") or cycle.get("keywords") or []
                    blob = f"{hit.get('title')} {hit.get('snippet')} {url}".lower()
                    row_out = {
                        "url": url,
                        "poster_slug": poster_slug_from_url(url),
                        "title": hit.get("title") or "",
                        "snippet": hit.get("snippet") or "",
                        "content_source": "role_search_direct",
                        "cycle_id": cycle["id"],
                        "search_query": q,
                        "search_query_id": row["id"],
                        "matched_roles": [k for k in kws if k.lower() in blob],
                        "post_date_approx": post_day.isoformat() if post_day else None,
                        "emails_found": base.extract_emails(
                            f"{hit.get('title')}\n{hit.get('snippet')}"
                        ),
                        "engine": hit.get("engine"),
                        "scraped_at": datetime.now(timezone.utc).isoformat(),
                        "applied": False,
                    }
                    if key in by_url:
                        prev = by_url[key]
                        row_out["applied"] = bool(prev.get("applied"))
                        if prev.get("applied_at"):
                            row_out["applied_at"] = prev["applied_at"]
                        if prev.get("linkedin_body"):
                            row_out["linkedin_body"] = prev["linkedin_body"]
                            row_out["emails_found"] = (
                                prev.get("emails_found") or row_out["emails_found"]
                            )
                    else:
                        new_count += 1
                    by_url[key] = row_out

                if skipped_no_email:
                    print(
                        f"  [filter] skipped {skipped_no_email} LinkedIn hits "
                        f"with no email in SERP snippet"
                    )

                if args.smoke:
                    print("Smoke stop after first query.")
                    break
            if args.smoke:
                break
    finally:
        base.ENGINES = orig_engines  # type: ignore[misc]
        base.close_browser()

    merged = sorted(
        by_url.values(),
        key=lambda r: (r.get("post_date_approx") or "", r.get("scraped_at") or ""),
        reverse=True,
    )
    save_posts(merged)

    state = load_state()
    state.update(
        {
            "last_run_at": datetime.now(timezone.utc).isoformat(),
            "date_filter": "off",
            "last_new_posts": new_count,
            "last_urls_kept": kept,
            "last_urls_scanned_matching": scanned,
            "cycles_run": cycles_done,
            "queries_run": queries_done,
            "engines": engines,
            "smoke": bool(args.smoke),
            "next_cycle_index": next_idx if next_idx is not None else 0,
            "next_cycle_id": cycles[next_idx]["id"] if cycles else None,
        }
    )
    save_state(state)

    print_summary(
        "ROLE CYCLE SUMMARY",
        [
            ("Cycles run", ", ".join(cycles_done)),
            ("Queries run", len(queries_done)),
            ("Matching hits kept", kept),
            ("New this run", new_count),
            ("Total on file", len(merged)),
            ("Next cycle", state.get("next_cycle_id") or ""),
            ("Output", POSTS_JSON.name),
        ],
        note="Next: enrich + send with --posts roles/data/role_scraped_posts.json",
    )
    _ntfy(
        f"Done: Role hiring search (+{new_count})",
        f"Cycles: {', '.join(cycles_done) or '-'}\n"
        f"Kept: {kept} | New: {new_count} | Total: {len(merged)}\n"
        f"Next cycle: {state.get('next_cycle_id') or '-'}",
        tags="white_check_mark",
    )


if __name__ == "__main__":
    main()
