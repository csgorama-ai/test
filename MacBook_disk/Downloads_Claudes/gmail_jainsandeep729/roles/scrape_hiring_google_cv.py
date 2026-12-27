#!/usr/bin/env python3
"""CV/@ LinkedIn hiring search (emails in SERP snippet) — separate from role scrape.

Uses google_cv_search_queries.json → roles/data/google_cv_*.json.

Same query that works well in manual Google. Under Playwright, Google often
shows endless image captchas (even on mobile hotspot), so **default engine is
Brave**. Pass --engine google if you want to try Google again.

Query shape (per role keyword):
  site:linkedin.com/posts/ "{keyword}"
  ("hiring" OR "we are hiring" OR "urgent hiring")
  ("send CV" OR …) "@"

Default: first cycle (program_manager) only.

Usage:
  .../python -u roles/scrape_hiring_google_cv.py --headed
  .../python -u roles/scrape_hiring_google_cv.py --headed --engine google

Send:
  .../python -u profiles/send_job_applications.py --posts roles/data/google_cv_scraped_posts.json
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
DATA = DIR / "data"
QUERIES_JSON = DIR / "google_cv_search_queries.json"
STATE_JSON = DATA / "google_cv_scrape_state.json"
POSTS_JSON = DATA / "google_cv_scraped_posts.json"

sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "profiles"))
sys.path.insert(0, str(DIR))

import scrape_hiring_posts as base  # noqa: E402
import scrape_hiring_by_role as role  # noqa: E402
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


def main() -> None:
    # Point the shared role helpers at this variant's files
    role.QUERIES_JSON = QUERIES_JSON
    role.STATE_JSON = STATE_JSON
    role.POSTS_JSON = POSTS_JSON
    role.DATA = DATA

    ap = argparse.ArgumentParser(
        description="Google-only CV/@ LinkedIn hiring search (emails from SERP snippet)"
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--headed", action="store_true", help="Show Chrome (needed for captcha)")
    ap.add_argument(
        "--engine",
        default="brave",
        help="Search engine (default: brave — Google Playwright often hits hard captchas)",
    )
    ap.add_argument("--cycle", help="Cycle id (default: first enabled = program_manager)")
    ap.add_argument("--all-cycles", action="store_true")
    ap.add_argument(
        "--keep-without-email",
        action="store_true",
        help="Keep hits even if snippet has no email (default: require email in snippet)",
    )
    args = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    start_run_log(DATA, prefix="google_cv_scrape")

    base._HEADED = bool(args.headed)
    base.PAUSE_BETWEEN_QUERIES_MIN, base.PAUSE_BETWEEN_QUERIES_MAX = (
        role.ROLE_PAUSE_BETWEEN_QUERIES
    )
    base.PAUSE_BETWEEN_ENGINES_MIN, base.PAUSE_BETWEEN_ENGINES_MAX = (
        role.ROLE_PAUSE_BETWEEN_ENGINES
    )

    cfg = role.load_config()
    cycles = role.enabled_cycles(cfg)
    # Default: first cycle only (program_manager) — good for a mobile-hotspot test
    cycle_id = args.cycle
    all_cycles = bool(args.all_cycles)
    if not cycle_id and not all_cycles:
        cycle_id = cycles[0]["id"] if cycles else None

    to_run, next_idx = role.pick_cycles_for_run(
        cycles,
        cycle_id=cycle_id,
        all_cycles=all_cycles,
        smoke=False,
    )
    engines = [args.engine.strip().lower() or "brave"]
    require_email = not bool(args.keep_without_email)

    print()
    print("=" * 60)
    print("CV/@ SERP SEARCH (separate from scrape_hiring_by_role.py)")
    print(f"  Engine: {engines[0]}")
    if engines[0] == "google":
        print("  Note: Google under automation often shows hard image captchas.")
        print("  Prefer default Brave, or type s to skip if stuck.")
    print("  Emails expected in SERP snippet — no LinkedIn open")
    print("  Query file:", QUERIES_JSON.name)
    print("  Output:", POSTS_JSON)
    print("=" * 60)
    print()
    print(f"Mode: {'DRY-RUN' if args.dry_run else 'FULL'}")
    print(
        "SERP email filter: "
        + ("ON" if require_email else "OFF (--keep-without-email)")
    )
    print(f"Engines: {', '.join(engines)}")
    print("This run:")
    plan_rows = []
    for c in to_run:
        qs = role.build_cycle_queries(cfg, c)
        print(f"  • [{c['id']}] {c['label']} — keywords={c['keywords']}")
        for q in qs:
            print(f"      - {q['q']}")
        plan_rows.append((c["id"], len(qs)))

    if args.dry_run:
        print_summary(
            "GOOGLE CV PLAN",
            [
                ("Cycles", ", ".join(c["id"] for c in to_run)),
                ("Queries", sum(n for _, n in plan_rows)),
                ("Engine", engines[0]),
                ("Posts file", POSTS_JSON.name),
            ],
            note="Default engine is Brave (Google captchas under Playwright). Re-run with --headed.",
        )
        return

    _ntfy(
        "Started: Google CV/@ search",
        "Cycles: " + ", ".join(c["id"] for c in to_run),
        tags="hourglass_flowing_sand",
    )

    orig_engines = base.ENGINES
    base.ENGINES = tuple(engines)  # type: ignore[misc]

    existing = role.load_posts()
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
                    *role.ROLE_PAUSE_BETWEEN_CYCLES,
                    f"between cycles (before {cycle['id']})",
                )
            qs = role.build_cycle_queries(cfg, cycle)
            role_re = role.keyword_match_re(list(cycle.get("keywords") or []))
            print(f"\n######## CYCLE [{cycle['id']}] {cycle['label']} ########")
            cycles_done.append(cycle["id"])

            for qi, row in enumerate(qs):
                q = row["q"]
                if qi:
                    base.cool_off(*role.ROLE_PAUSE_BETWEEN_QUERIES, "between queries")
                print(f"\n=== Q{qi+1}/{len(qs)} [{row['id']}] ===\n  {q}")
                queries_done.append(row["id"])
                hits = base.search_direct(q, slug="")
                skipped_no_email = 0
                for hit in hits:
                    if not role.keep_hit(
                        hit,
                        role_re,
                        require_email_in_snippet=require_email,
                    ):
                        blob0 = f"{hit.get('title') or ''} {hit.get('snippet') or ''}"
                        if (
                            require_email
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
                    emails = base.extract_emails(
                        f"{hit.get('title')}\n{hit.get('snippet')}"
                    )
                    row_out = {
                        "url": url,
                        "poster_slug": role.poster_slug_from_url(url),
                        "title": hit.get("title") or "",
                        "snippet": hit.get("snippet") or "",
                        "content_source": "google_cv_serp",
                        "cycle_id": cycle["id"],
                        "search_query": q,
                        "search_query_id": row["id"],
                        "matched_roles": [k for k in kws if k.lower() in blob],
                        "post_date_approx": post_day.isoformat() if post_day else None,
                        "emails_found": emails,
                        "engine": hit.get("engine"),
                        "scraped_at": datetime.now(timezone.utc).isoformat(),
                        "applied": False,
                    }
                    if key in by_url:
                        prev = by_url[key]
                        row_out["applied"] = bool(prev.get("applied"))
                        if prev.get("applied_at"):
                            row_out["applied_at"] = prev["applied_at"]
                    else:
                        new_count += 1
                    by_url[key] = row_out
                    print(f"  + {emails} | {url[:90]}")

                if skipped_no_email:
                    print(
                        f"  [filter] skipped {skipped_no_email} LinkedIn hits "
                        f"with no email in SERP snippet"
                    )
    finally:
        base.ENGINES = orig_engines  # type: ignore[misc]
        base.close_browser()

    merged = sorted(
        by_url.values(),
        key=lambda r: (r.get("post_date_approx") or "", r.get("scraped_at") or ""),
        reverse=True,
    )
    role.save_posts(merged)

    state = role.load_state()
    state.update(
        {
            "last_run_at": datetime.now(timezone.utc).isoformat(),
            "variant": "google_cv",
            "last_new_posts": new_count,
            "last_urls_kept": kept,
            "cycles_run": cycles_done,
            "queries_run": queries_done,
            "engines": engines,
            "next_cycle_index": next_idx if next_idx is not None else 0,
            "next_cycle_id": cycles[next_idx]["id"] if cycles else None,
        }
    )
    role.save_state(state)

    pending_email = sum(
        1 for p in merged if not p.get("applied") and (p.get("emails_found") or [])
    )
    print_summary(
        "GOOGLE CV SUMMARY",
        [
            ("Cycles run", ", ".join(cycles_done)),
            ("Hits with email kept", kept),
            ("New this run", new_count),
            ("Pending with email", pending_email),
            ("Total on file", len(merged)),
            ("Output", POSTS_JSON.name),
        ],
        note="Send: profiles/send_job_applications.py --posts roles/data/google_cv_scraped_posts.json",
    )
    _ntfy(
        f"Done: Google CV/@ (+{new_count})",
        f"Kept: {kept} | Pending email: {pending_email} | File: {POSTS_JSON.name}",
        tags="white_check_mark",
    )


if __name__ == "__main__":
    main()
