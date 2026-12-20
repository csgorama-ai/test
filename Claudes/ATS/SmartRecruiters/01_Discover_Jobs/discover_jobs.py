"""Script 01: list open jobs for SmartRecruiters companies via the public Posting API.

No login, no API key, no browser. Stores matching jobs in data/ats_smartrecruiters.db.

    python discover_jobs.py                 # all companies in config/companies.json
    python discover_jobs.py --company Visa  # one company
    python discover_jobs.py --all-titles    # ignore title keyword filters
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared import common  # noqa: E402

API = "https://api.smartrecruiters.com/v1/companies/{company}/postings"
UA = {"User-Agent": "Mozilla/5.0 (PlacementHub job search helper)"}


def get_json(url: str) -> dict | None:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (404, 400):
            return None
        raise


def title_ok(title: str, include: list[str], exclude: list[str], all_titles: bool) -> bool:
    t = title.lower()
    if any(x in t for x in exclude):
        return False
    return True if all_titles else any(k in t for k in include)


def fetch_company(company: str, countries: list[str], page_size: int, pause: float):
    """Yield postings for a company (all pages, each configured country)."""
    for country in countries or [""]:
        offset = 0
        while True:
            q = {"limit": page_size, "offset": offset}
            if country:
                q["country"] = country
            data = get_json(API.format(company=company) + "?" + urllib.parse.urlencode(q))
            if data is None:
                yield None
                return
            items = data.get("content", [])
            for it in items:
                yield it
            offset += len(items)
            if not items or offset >= data.get("totalFound", 0):
                break
            time.sleep(pause)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--company", help="only this company id")
    ap.add_argument("--all-titles", action="store_true", help="do not filter by title keywords")
    args = ap.parse_args()

    st = common.load_settings()
    companies = [args.company] if args.company else common.load_companies()["companies"]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=st["recency_days"])
    con = common.db()
    total_new = 0

    for n, cid in enumerate(companies):
        if n:   # human speed between companies (Claudes/AGENTS.md section 3)
            time.sleep(random.uniform(6, 15))
        count = kept = new = 0
        invalid = False
        for p in fetch_company(cid, st["country_filter"], st["api_page_size"], st["api_pause_seconds"]):
            if p is None:
                invalid = True
                break
            count += 1
            released = p.get("releasedDate", "")
            try:
                if dt.datetime.fromisoformat(released.replace("Z", "+00:00")) < cutoff:
                    continue
            except ValueError:
                pass
            if not title_ok(p["name"], st["title_keywords"], st["title_exclude"], args.all_titles):
                continue
            kept += 1
            real_id = p["company"]["identifier"]
            job_url = f"https://jobs.smartrecruiters.com/{real_id}/{p['id']}"
            apply_url = f"https://jobs.smartrecruiters.com/oneclick-ui/company/{real_id}/publication/{p['uuid']}?dcr_ci={real_id}"
            loc = p.get("location", {})
            cur = con.execute(
                """INSERT OR IGNORE INTO sr_jobs
                   (job_url, apply_url, company_id, posting_id, title, location, country, released, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (job_url, apply_url, real_id, p["id"], p["name"], loc.get("fullLocation", ""),
                 loc.get("country", ""), released, common.now()),
            )
            new += cur.rowcount
        status = "invalid" if invalid else "ok"
        con.execute(
            "INSERT OR REPLACE INTO sr_companies (company_id,name,total_postings,checked_at,status) VALUES (?,?,?,?,?)",
            (cid, cid, count, common.now(), status),
        )
        con.commit()
        total_new += new
        print(f"{cid:28s} {'INVALID ID' if invalid else f'{count:4d} postings in {st['country_filter']}, {kept} match titles, {new} new'}")

    pending = con.execute("SELECT COUNT(*) FROM sr_jobs WHERE status='pending'").fetchone()[0]
    print(f"\nDone. {total_new} new jobs. Pending total: {pending}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
