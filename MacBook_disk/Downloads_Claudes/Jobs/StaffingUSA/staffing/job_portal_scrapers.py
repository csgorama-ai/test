"""
Multi-portal employer scraper for US, European, Gulf, and Singapore/APAC IT Staffing.
Scrapes employer names from:
  - Singapore/APAC: JobStreet SG, Foundit SG
  - Gulf: GulfTalent, Bayt
  - Europe: CWJobs (UK), Reed (UK), StepStone (Europe), Pracuj.pl (Poland)
  - US: TechFetch, ZipRecruiter, Indeed
then resolves official websites & contact emails.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
from typing import Any
from urllib.parse import quote_plus

from playwright.async_api import Page, async_playwright

from .browser_utils import dismiss_page_obstructions, launch_context, scrape_complete_beep
from .dice_scraper import process_employer, normalize_employer_name, DICE_TECHNOLOGY_KEYWORDS
from .staffing_db import StaffingDB

logger = logging.getLogger("job_portal_scrapers")

EUROPEAN_TECH_KEYWORDS = [
    "IT recruitment",
    "software engineer recruitment",
    "cloud developer recruitment",
    "DevOps recruitment",
    "data engineering recruitment",
    "cybersecurity recruitment",
    "Java developer recruitment",
    "Python developer recruitment",
    "React developer recruitment",
    "full stack recruitment",
]

GULF_TECH_KEYWORDS = [
    "IT recruitment",
    "software recruitment",
    "tech staffing",
    "cloud developer recruitment",
    "DevOps recruitment",
    "data engineer recruitment",
    "cybersecurity recruitment",
]

SINGAPORE_TECH_KEYWORDS = [
    "IT recruitment Singapore",
    "software recruitment Singapore",
    "tech staffing Singapore",
    "cloud developer recruitment Singapore",
    "DevOps recruitment Singapore",
    "data engineer recruitment Singapore",
    "cybersecurity recruitment Singapore",
]

def get_techfetch_url(query: str, page_num: int = 1) -> str:
    q_esc = quote_plus(query)
    return f"https://www.techfetch.com/it-jobs-search?keyword={q_esc}&page={page_num}"

def get_ziprecruiter_url(query: str, page_num: int = 1) -> str:
    q_esc = quote_plus(query)
    return f"https://www.ziprecruiter.com/candidate/search?search={q_esc}&location=United+States&page={page_num}"

def get_indeed_url(query: str, start: int = 0) -> str:
    q_esc = quote_plus(query)
    return f"https://www.indeed.com/jobs?q={q_esc}&l=United+States&start={start}"

def get_cwjobs_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.cwjobs.co.uk/jobs/{slug}"

def get_stepstone_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.stepstone.de/jobs/{slug}"

def get_reed_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.reed.co.uk/jobs/{slug}-jobs"

def get_pracuj_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.pracuj.pl/praca/{slug};kw"

def get_gulftalent_url(query: str) -> str:
    return "https://www.gulftalent.com/uae/jobs"

def get_bayt_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.bayt.com/en/international/jobs/{slug}-jobs/"

def get_jobstreet_sg_url(query: str) -> str:
    slug = quote_plus(query.lower())
    return f"https://www.jobstreet.com.sg/{slug}-jobs"

def get_foundit_sg_url(query: str) -> str:
    q_esc = quote_plus(query)
    return f"https://www.foundit.sg/srp/results?query={q_esc}"


async def collect_jobstreet_sg_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(SINGAPORE_TECH_KEYWORDS)
    logger.info("JobStreet (Singapore) search query: '%s'", query)
    url = get_jobstreet_sg_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["[data-automation='job-company']", "a[href*='/company/']", "a[data-automation='job-company']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  JobStreet (SG) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("JobStreet SG scrape warning: %s", exc)
    return employers[:limit]


async def collect_foundit_sg_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(SINGAPORE_TECH_KEYWORDS)
    logger.info("Foundit (Singapore) search query: '%s'", query)
    url = get_foundit_sg_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["a.company-name", ".company-name", "[class*='company']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  Foundit (SG) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("Foundit SG scrape warning: %s", exc)
    return employers[:limit]


async def collect_gulftalent_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(GULF_TECH_KEYWORDS)
    logger.info("GulfTalent (Gulf) search query: '%s'", query)
    url = get_gulftalent_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["a[href*='/companies/']", ".text-muted", ".company-name"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  GulfTalent employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("GulfTalent scrape warning: %s", exc)
    return employers[:limit]


async def collect_bayt_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(GULF_TECH_KEYWORDS)
    logger.info("Bayt (Gulf) search query: '%s'", query)
    url = get_bayt_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["a[href*='/company/']", ".jb-company", "[data-js-job-company]"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  Bayt (Gulf) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("Bayt scrape warning: %s", exc)
    return employers[:limit]


async def collect_cwjobs_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(EUROPEAN_TECH_KEYWORDS)
    logger.info("CWJobs (UK) search query: '%s'", query)
    url = get_cwjobs_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["a[href*='/company/']", ".company-name", "[data-at='job-item-company-name']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  CWJobs (UK) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("CWJobs scrape warning: %s", exc)
    return employers[:limit]


async def collect_reed_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(EUROPEAN_TECH_KEYWORDS)
    logger.info("Reed (UK) search query: '%s'", query)
    url = get_reed_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["a.posted-by__company-name", "a[href*='/company/']", "[class*='posted-by']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  Reed (UK) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("Reed scrape warning: %s", exc)
    return employers[:limit]


async def collect_stepstone_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(EUROPEAN_TECH_KEYWORDS)
    logger.info("StepStone (Germany/EU) search query: '%s'", query)
    url = get_stepstone_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["[data-at='job-item-company-name']", "a[href*='/organisation/']", ".res-1k046m8"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  StepStone (EU) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("StepStone scrape warning: %s", exc)
    return employers[:limit]


async def collect_pracuj_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(EUROPEAN_TECH_KEYWORDS)
    logger.info("Pracuj.pl (Poland/CEE) search query: '%s'", query)
    url = get_pracuj_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["[data-test='text-company-name']", "[data-test='company-name']", "h3[data-test]"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  Pracuj.pl (Poland) employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("Pracuj.pl scrape warning: %s", exc)
    return employers[:limit]


async def collect_techfetch_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(DICE_TECHNOLOGY_KEYWORDS)
    logger.info("TechFetch search query: '%s'", query)
    url = get_techfetch_url(query)
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = [".company_name", "a[href*='company']", ".job-company", "[class*='company']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  TechFetch employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("TechFetch scrape warning: %s", exc)
    return employers[:limit]


async def collect_ziprecruiter_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(DICE_TECHNOLOGY_KEYWORDS)
    logger.info("ZipRecruiter search query: '%s IT Staffing'", query)
    url = get_ziprecruiter_url(f"{query} IT Staffing")
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["[data-testid='job-card-company-name']", "a.name_link", ".hiring_company", "a[href*='/c/']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  ZipRecruiter employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("ZipRecruiter scrape warning: %s", exc)
    return employers[:limit]


async def collect_indeed_employers(page: Page, db: StaffingDB, limit: int = 10) -> list[str]:
    query = random.choice(DICE_TECHNOLOGY_KEYWORDS)
    logger.info("Indeed search query: '%s staffing'", query)
    url = get_indeed_url(f"{query} staffing")
    employers: list[str] = []
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await dismiss_page_obstructions(page)
        await page.wait_for_timeout(2000)

        selectors = ["[data-testid='company-name']", ".companyName", "span.company_name", "a[href*='/cmp/']"]
        seen = set()
        for sel in selectors:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(employers) >= limit: break
                try:
                    raw = await loc.nth(i).inner_text(timeout=1500)
                    name = normalize_employer_name(raw)
                    if name and name.lower() not in seen and not db.dice_employer_processed(name):
                        seen.add(name.lower())
                        employers.append(name)
                        logger.info("  Indeed employer: %s", name)
                except Exception:
                    continue
            if len(employers) >= limit: break
    except Exception as exc:
        logger.warning("Indeed scrape warning: %s", exc)
    return employers[:limit]


async def run_portal_scrapes(
    db: StaffingDB,
    *,
    limit_per_portal: int = 10,
    browser: str = "auto",
) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "employers_collected": 0,
        "processed": 0,
        "found_email": 0,
        "no_email": 0,
        "no_website": 0,
        "outcomes": [],
    }

    async with async_playwright() as playwright:
        context, _ = await launch_context(playwright, browser)
        page = await context.new_page()
        page.set_default_timeout(30_000)

        # Singapore/APAC Portals
        logger.info("=== Portals: Scraping JobStreet (Singapore/APAC) ===")
        js_employers = await collect_jobstreet_sg_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping Foundit (Singapore/APAC) ===")
        fi_employers = await collect_foundit_sg_employers(page, db, limit=limit_per_portal)

        # Gulf Portals
        logger.info("=== Portals: Scraping GulfTalent (Gulf) ===")
        gt_employers = await collect_gulftalent_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping Bayt (Gulf) ===")
        bayt_employers = await collect_bayt_employers(page, db, limit=limit_per_portal)

        # European Portals
        logger.info("=== Portals: Scraping CWJobs (UK) ===")
        cw_employers = await collect_cwjobs_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping Reed (UK) ===")
        reed_employers = await collect_reed_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping StepStone (Germany/Europe) ===")
        ss_employers = await collect_stepstone_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping Pracuj.pl (Poland/CEE) ===")
        pracuj_employers = await collect_pracuj_employers(page, db, limit=limit_per_portal)

        # US Portals
        logger.info("=== Portals: Scraping TechFetch ===")
        tf_employers = await collect_techfetch_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping ZipRecruiter ===")
        zr_employers = await collect_ziprecruiter_employers(page, db, limit=limit_per_portal)

        logger.info("=== Portals: Scraping Indeed ===")
        ind_employers = await collect_indeed_employers(page, db, limit=limit_per_portal)

        all_employers = list(set(
            js_employers + fi_employers +
            gt_employers + bayt_employers +
            cw_employers + reed_employers + ss_employers + pracuj_employers +
            tf_employers + zr_employers + ind_employers
        ))
        stats["employers_collected"] = len(all_employers)
        logger.info("Total unique job portal employers collected: %s", len(all_employers))

        for idx, name in enumerate(all_employers, 1):
            logger.info(
                "[Job Portals %s/%s | Left: %s | Found Email: %s] Processing %s...",
                idx,
                len(all_employers),
                len(all_employers) - idx,
                stats["found_email"],
                name,
            )
            outcome = await process_employer(page, db, name)
            stats["outcomes"].append(outcome)
            stats["processed"] += 1
            st = outcome.get("status")
            if st in ("found", "email_exists"):
                stats["found_email"] += 1
            elif st == "no_email":
                stats["no_email"] += 1
            elif st == "no_website":
                stats["no_website"] += 1

        await context.close()

    return stats


def portal_scrape_sync(db: StaffingDB, **kwargs: Any) -> dict[str, Any]:
    return asyncio.run(run_portal_scrapes(db, **kwargs))
