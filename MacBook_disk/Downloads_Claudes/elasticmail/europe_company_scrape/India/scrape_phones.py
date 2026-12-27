#!/usr/bin/env python3
"""Part 2 — Phone numbers for EXISTING India employers (Internsafar / PlacementHub).

Backfills phones for companies already in data/companies_india.db.
Crawls each company website (homepage + contact/about) — no search engine.
Uses CollegePhoneNumbers/phone_extract.py for Indian mobile / landline / toll_free.
Resumable via phone_scrape_queue; results in company_phones.

For discovering NEW employers with phones in one pass, use scrape_new_with_phones.py.

    python3 scrape_phones.py
    python3 scrape_phones.py --workers 1 --limit 500
    python3 scrape_phones.py --status
    python3 scrape_phones.py --export data/india_employer_phones.csv
    python3 scrape_phones.py --retry-failed
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

COUNTRY_DIR = Path(__file__).resolve().parent
ROOT = COUNTRY_DIR.parent
for _p in (str(COUNTRY_DIR), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from shared import db as dbmod  # noqa: E402
import employer_phones_db as phones_db  # noqa: E402
from shared.phone_crawl import crawl_site_for_phones  # noqa: E402

_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

DEFAULT_DB = COUNTRY_DIR / "data" / "companies_india.db"
DEFAULT_CONFIG = COUNTRY_DIR / "config_phones.json"
LOGS_DIR = COUNTRY_DIR / "logs"
SUMMARY_WIDTH = 62


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"employer_phones_{stamp}.log"
    logger = logging.getLogger("india_employer_phones")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (
        logging.FileHandler(log_path, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def start_caffeinate() -> subprocess.Popen | None:
    if sys.platform != "darwin":
        return None
    try:
        return subprocess.Popen(
            ["caffeinate", "-dims", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None


def stop_caffeinate(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


def export_phones(conn, path: Path, phone_type: str | None = None) -> int:
    rows = conn.execute(
        f"""
        SELECT c.name AS company_name, c.city, c.website, c.domain,
               p.phone, p.phone_type, p.is_whatsapp, p.phone_display,
               p.source, p.source_url, p.found_at
        FROM company_phones p
        JOIN companies c ON c.id = p.company_id
        {"WHERE p.phone_type = ?" if phone_type else ""}
        ORDER BY c.city, c.name, p.phone_type
        """,
        [phone_type] if phone_type else [],
    ).fetchall()
    cols = [
        "company_name", "city", "website", "domain", "phone", "phone_type",
        "is_whatsapp", "phone_as_written", "source", "source_url", "found_at",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(tuple(r) for r in rows)
    return len(rows)


def scrape_one(row, cfg: dict) -> dict:
    try:
        phones, pages, err = crawl_site_for_phones(
            row["website"] or "",
            max_pages=int(cfg.get("max_pages_per_company") or 4),
            max_phones=int(cfg.get("max_phones_per_company") or 10),
            timeout=float(cfg.get("timeout_seconds") or 12),
        )
        if err == "no_website":
            return {"row": row, "status": "no_website", "phones": [], "pages": 0, "error": None}
        if err and not phones:
            return {"row": row, "status": "failed", "phones": [], "pages": pages, "error": err}
        return {
            "row": row,
            "status": "found" if phones else "none",
            "phones": phones,
            "pages": pages,
            "error": None,
        }
    except Exception as exc:
        return {
            "row": row,
            "status": "failed",
            "phones": [],
            "pages": 0,
            "error": f"{type(exc).__name__}: {exc}",
        }


def print_status(conn) -> None:
    print("India employer phone scrape stats:")
    for k, v in phones_db.phone_stats(conn).items():
        print(f"  {k:28} {v}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--export", type=Path, default=None)
    parser.add_argument("--type", dest="phone_type", default=None,
                        help="With --export: mobile | landline | toll_free")
    parser.add_argument("--retry-failed", action="store_true",
                        help="Re-queue failed / none / no_website")
    parser.add_argument("--init-only", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config) if args.config.is_file() else {}
    workers = int(args.workers if args.workers is not None else (cfg.get("workers") or 2))
    progress_every = int(cfg.get("progress_every") or 1000)
    pause = cfg.get("pause_between_companies_seconds") or [1.0, 2.5]

    conn = dbmod.connect(args.db)
    dbmod.init_schema(conn)
    phones_db.init_phone_schema(conn)
    seeded = phones_db.seed_queue(conn)

    if args.retry_failed:
        n = phones_db.requeue_status(conn, ["failed", "none", "no_website"])
        print(f"Re-queued {n} companies (failed/none/no_website)")

    if args.status:
        print_status(conn)
        return 0

    if args.export:
        n = export_phones(conn, args.export, args.phone_type)
        print(f"Exported {n} rows -> {args.export}")
        return 0

    pending = phones_db.count_pending(conn)
    target = min(args.limit, pending) if args.limit else pending
    print("=" * SUMMARY_WIDTH)
    print(f"India employer phones | DB={args.db}")
    print(f"Queued new={seeded} | pending={pending} | this run={target} | workers={workers}")
    print("=" * SUMMARY_WIDTH)
    if args.init_only:
        return 0
    if target <= 0:
        print("Nothing pending.")
        return 0

    logger = setup_logging()
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: India employer phones",
            f"This run: {target} companies ({pending} pending)\nntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )

    caf = start_caffeinate() if cfg.get("caffeinate", True) else None
    done = found = 0
    started = time.time()
    try:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            while not args.limit or done < target:
                take = workers * 4
                if args.limit:
                    take = min(take, target - done)
                batch = phones_db.claim_companies(conn, take)
                if not batch:
                    break
                for res in pool.map(lambda r: scrape_one(r, cfg), batch):
                    row = res["row"]
                    name = (row["name"] or row["website"] or "")[:50]
                    if res["phones"]:
                        phones_db.save_phones(
                            conn, row["company_id"], row["name"] or "", res["phones"],
                        )
                        conn.commit()
                    phones_db.finish_company(
                        conn,
                        row["company_id"],
                        res["status"],
                        phones=len(res["phones"]),
                        pages=res["pages"],
                        error=res.get("error"),
                    )
                    done += 1
                    if res["status"] == "found":
                        found += 1
                    n_phones = len(res["phones"])
                    logger.info(
                        "[%s/%s %.1f%%] %-6s %s | phones=%s pages=%s%s",
                        done,
                        target,
                        100 * done / max(target, 1),
                        res["status"],
                        name,
                        n_phones,
                        res["pages"],
                        f" | {res['error']}" if res.get("error") else "",
                    )
                    if progress_every and done % progress_every == 0:
                        hours = max((time.time() - started) / 3600, 1e-6)
                        rate = done / hours
                        left_h = (target - done) / rate if rate else 0
                        msg = (
                            f"Progress: {done}/{target} ({100 * done / max(target, 1):.1f}%) | "
                            f"found {found} | {rate:.0f}/h | ~{left_h:.1f} h left"
                        )
                        logger.info(msg)
                        if not os.environ.get("NTFY_OUTER_WRAP"):
                            ntfy_notify(
                                f"India phones: {done}/{target}",
                                msg,
                                tags="chart_with_upwards_trend",
                            )
                    lo, hi = float(pause[0]), float(pause[-1])
                    time.sleep(random.uniform(lo, hi))
    except Exception as exc:
        ntfy_notify(
            "Failed: India employer phones",
            f"{type(exc).__name__}: {exc}",
            tags="x",
            priority="high",
        )
        raise
    finally:
        stop_caffeinate(caf)

    st = phones_db.phone_stats(conn)
    hours = max((time.time() - started) / 3600, 1e-6)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s done, %s with phones (%.1f h)", done, found, hours)
    for k, v in st.items():
        logger.info("  %-28s %s", f"{k}:", v)
    logger.info("=" * SUMMARY_WIDTH)
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: India employer phones",
            f"{done} done, {found} with phones in {hours:.1f} h | "
            f"DB phones={st.get('phones_total')} companies={st.get('companies_with_phone')}",
            tags="white_check_mark",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
