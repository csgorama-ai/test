"""
Scrape officer contacts from india.gov.in Contact Directory.

Uses the site's JSON API (no browser required). Resumes from the last saved
organization index on every run unless --reset is passed.

Source: https://www.india.gov.in/directory/contact-directory
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import project_paths  # noqa: F401 — sets up lib/ on sys.path

from india_govt_api import IndiaGovtAPI, IndiaGovtAPIError
from india_govt_db import (
    connect_db,
    count_officers,
    count_officers_with_email,
    count_organizations,
    export_officers_csv,
    get_next_index,
    save_organization,
    set_next_index,
)
from project_paths import (
    CENTRAL_ORGS_CACHE,
    DATA_DIR,
    DEFAULT_CONFIG,
    DEFAULT_DB,
    LOGS_DIR,
    PROJECT_ROOT,
)

DEFAULT_BATCH = 10
# Matches Crawl-delay in https://www.india.gov.in/robots.txt
DEFAULT_DELAY = 10.0

SUMMARY_WIDTH = 62


def log_summary(
    logger: logging.Logger,
    *,
    title: str,
    current: dict[str, int | str] | None = None,
    cumulative: dict[str, int | str],
    footer: str | None = None,
) -> None:
    """Print a boxed summary block for current run and cumulative totals."""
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


def cumulative_stats(
    conn,
    *,
    category: str,
    start_index: int,
    list_total: int,
    remaining: int,
) -> dict[str, int | str]:
    return {
        "Category": category,
        "Organizations": count_organizations(conn),
        "Officers": count_officers(conn),
        "Officers with email": count_officers_with_email(conn),
        "Resume index": start_index,
        "List progress": f"{start_index}/{list_total}",
        "Remaining": remaining,
    }


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"scrape_{stamp}.log"
    logger = logging.getLogger("india_govt_scrape")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.info("Log file: %s", log_path)
    return logger


def load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_cached_orgs(path: Path) -> list[dict] | None:
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    orgs = payload.get("organizations")
    if not isinstance(orgs, list):
        raise RuntimeError(f"Unexpected cache shape in {path.name}")
    return orgs


def save_cached_orgs(path: Path, orgs: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"organizations": orgs}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape india.gov.in ministry/department officer contacts."
    )
    parser.add_argument(
        "--category",
        choices=["ug", "sg"],
        default="ug",
        help="Directory category to scrape: ug = central/union, sg = state/UT (default: ug)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"Optional JSON config (default: {DEFAULT_CONFIG.name})",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"SQLite database path (default: {DEFAULT_DB})",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=CENTRAL_ORGS_CACHE,
        help=f"Cached organization list JSON (default: {CENTRAL_ORGS_CACHE.name})",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=DEFAULT_BATCH,
        metavar="N",
        help=f"Organizations to process per run (default: {DEFAULT_BATCH})",
    )
    parser.add_argument(
        "--max-orgs",
        type=int,
        default=0,
        metavar="N",
        help="Stop after N organizations from the list (0 = no limit).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY,
        metavar="SEC",
        help=f"Delay between API requests (default: {DEFAULT_DELAY})",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-download the organization list from the API.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the database and start from the beginning.",
    )
    parser.add_argument(
        "--export-csv",
        type=Path,
        metavar="PATH",
        help="Export all scraped officers to CSV after the run.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print current resume position and database counts, then exit.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logging()
    config = load_config(args.config.resolve()) if args.config else {}

    category = args.category
    batch_size = max(1, int(config.get("batch", args.batch)))
    max_orgs = int(config.get("max_orgs", args.max_orgs))
    delay = float(config.get("delay_seconds", args.delay))
    db_path: Path = Path(config.get("db_path", args.db)).resolve()
    
    # Resolve the cache path dynamically if it wasn't customized
    if config.get("cache_path"):
        cache_path = Path(config["cache_path"]).resolve()
    elif args.cache.resolve() != CENTRAL_ORGS_CACHE.resolve():
        cache_path = args.cache.resolve()
    else:
        cache_path = DATA_DIR / f"{category}_orgs.cache.json"

    # Swap to state cache if category is sg but cache resolves to default central cache
    if category == "sg" and cache_path.resolve() == CENTRAL_ORGS_CACHE.resolve():
        cache_path = DATA_DIR / "state_orgs.cache.json"

    if args.reset and db_path.is_file():
        db_path.unlink()
        logger.info("Reset: deleted %s", db_path.name)

    conn = connect_db(db_path)

    if args.status:
        start_index = get_next_index(conn, category=category)
        list_total = 0
        if cache_path.is_file():
            cached = load_cached_orgs(cache_path)
            list_total = len(cached) if cached else 0
        remaining = max(0, list_total - start_index) if list_total else 0
        log_summary(
            logger,
            title="Status",
            cumulative=cumulative_stats(
                conn,
                category=category,
                start_index=start_index,
                list_total=list_total or "—",
                remaining=remaining if list_total else "—",
            ),
        )
        conn.close()
        return 0

    start_index = 0 if args.reset else get_next_index(conn, category=category)
    limit = max_orgs if max_orgs > 0 else None

    try:
        orgs: list[dict] | None = None
        if args.refresh or not cache_path.is_file():
            logger.info("Fetching %s organization list from API...", "state" if category == "sg" else "central")
            api = IndiaGovtAPI(delay_seconds=delay)
            orgs = api.fetch_organizations(category=category)
            save_cached_orgs(cache_path, orgs)
            logger.info("Cached %s organizations to %s", len(orgs), cache_path.name)
        else:
            orgs = load_cached_orgs(cache_path)
            logger.info(
                "Using cached organization list (%s items) from %s",
                len(orgs),
                cache_path.name,
            )

        if not orgs:
            raise RuntimeError("No organizations available to scrape.")

        if limit is not None and start_index >= limit:
            log_summary(
                logger,
                title="Already complete",
                cumulative=cumulative_stats(
                    conn,
                    category=category,
                    start_index=start_index,
                    list_total=len(orgs),
                    remaining=0,
                ),
                footer=f"Row limit reached ({limit}). Use --reset or --max-orgs 0 to continue.",
            )
            conn.close()
            return 0

        end_index = start_index + batch_size
        if limit is not None:
            end_index = min(end_index, limit)
        end_index = min(end_index, len(orgs))

        if end_index <= start_index:
            log_summary(
                logger,
                title="Nothing to process",
                cumulative=cumulative_stats(
                    conn,
                    category=category,
                    start_index=start_index,
                    list_total=len(orgs),
                    remaining=0,
                ),
                footer="Organization list fully processed.",
            )
            conn.close()
            return 0

        baseline_orgs = count_organizations(conn)
        baseline_officers = count_officers(conn)
        baseline_emails = count_officers_with_email(conn)

        api = IndiaGovtAPI(delay_seconds=delay)
        run_officers = 0
        run_emails = 0
        run_orgs_failed = 0

        for idx in range(start_index, end_index):
            org = orgs[idx]
            title = org.get("title") or org.get("npi_alias") or org["npi_sanitized_id"]
            logger.info(
                "PROGRESS | Org %s/%s | %s",
                idx + 1,
                len(orgs),
                title[:80],
            )
            try:
                detail = api.fetch_organization_detail(org["npi_alias"], category=category)
            except IndiaGovtAPIError as exc:
                logger.warning("API error for %s: %s", title, exc)
                detail = None
                run_orgs_failed += 1

            officers = save_organization(conn, org_summary=org, detail=detail)
            org_officer_emails = sum(1 for o in officers if o.get("email"))
            run_officers += len(officers)
            run_emails += org_officer_emails
            logger.info(
                "PROGRESS | Saved %s officer(s) (%s with email) for %s",
                len(officers),
                org_officer_emails,
                title[:60],
            )

        set_next_index(conn, end_index, category=category)

        run_orgs = end_index - start_index
        total_orgs = count_organizations(conn)
        total_officers = count_officers(conn)
        total_emails = count_officers_with_email(conn)

        remaining = len(orgs) - end_index
        if limit is not None:
            remaining = min(remaining, max(0, limit - end_index))

        if remaining > 0:
            footer = f"Run again to continue ({remaining} organization(s) remaining)."
        else:
            footer = "Processed entire organization list."

        log_summary(
            logger,
            title="Scrape complete",
            current={
                "Organizations processed": run_orgs,
                "Organizations failed": run_orgs_failed,
                "Officers collected": run_officers,
                "Officers with email": run_emails,
                "New in DB (orgs)": total_orgs - baseline_orgs,
                "New in DB (officers)": total_officers - baseline_officers,
                "New in DB (emails)": total_emails - baseline_emails,
                "List indices": f"{start_index}–{end_index - 1}",
            },
            cumulative=cumulative_stats(
                conn,
                category=category,
                start_index=end_index,
                list_total=len(orgs),
                remaining=remaining,
            ),
            footer=footer,
        )

        if args.export_csv:
            rows = export_officers_csv(conn, args.export_csv.resolve())
            logger.info("Exported %s officer row(s) to %s", rows, args.export_csv)

        conn.close()
    except Exception as exc:
        logger.exception("Error: %s", exc)
        conn.close()
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
