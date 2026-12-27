#!/usr/bin/env python3
"""
Dice.com employer scraper — 5 employers per run.

1. Collect employer names from Dice job listings (login optional).
2. Google each employer as "{name} USA staffing" to find their website.
3. Extract email from landing page or contact page (search for @).
4. Record no_website / no_email in staffing_usa.db when applicable.

Usage:
  python dice_scraper.py
  python dice_scraper.py --limit 5 --browser auto
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import random
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, quote_plus

from playwright.async_api import Page, async_playwright

from .browser_utils import dismiss_page_obstructions, launch_context, scrape_complete_beep
from .paths import CONFIG_DIR, DATA_DIR, LOG_DIR
from .staffing_db import StaffingDB, clean_domain, dice_employer_domain, SCRAPE_SOURCE_DICE
from .staffing_scraper import google_search_urls, scrape_company_emails, check_for_captcha

_LOG_DIR = LOG_DIR
_STATE_PATH = DATA_DIR / "dice_scrape_state.json"
_CREDENTIALS_PATH = CONFIG_DIR / "dice_credentials.json"
_INDUSTRY = "us_it_staffing"
_DEFAULT_LIMIT = 5

logger = logging.getLogger("dice_scraper")

DICE_TECHNOLOGY_KEYWORDS = [
    "java",
    "python",
    "javascript",
    "react",
    "angular",
    "node",
    "aws",
    "cloud",
    "devops",
    "data engineer",
    "dotnet",
    "c#",
    "salesforce",
    "cybersecurity",
    "sap",
    "consultant",
    "full stack",
    "frontend",
    "backend",
    "qa automation",
    "business analyst",
    "project manager",
    "data analyst",
    "scrum master",
    "solution architect",
    "database administrator",
    "systems engineer",
    "network engineer",
    "security engineer",
    "cloud architect",
]

DICE_LOCATIONS = [
    "United States",
    "California",
    "New York",
    "Texas",
    "Florida",
    "Illinois",
    "Pennsylvania",
    "Ohio",
    "Georgia",
    "North Carolina",
    "Michigan",
    "New Jersey",
    "Virginia",
    "Washington",
    "Massachusetts",
    "Colorado",
    "Arizona",
    "Maryland",
    "Indiana",
    "Tennessee",
]

def get_dice_jobs_url(query: str, location: str, page_num: int) -> str:
    q_esc = quote_plus(query)
    loc_esc = quote_plus(location)
    return (
        f"https://www.dice.com/jobs"
        f"?q={q_esc}"
        f"&location={loc_esc}"
        f"&countryCode=US"
        f"&radius=30"
        f"&radiusUnit=mi"
        f"&pageSize=20"
        f"&page={page_num}"
    )


COMPANY_SELECTORS = [
    "[data-cy='companyNameLink']",
    "a[href*='/company-profile/']",
    "span[itemprop='name']",
]

JOB_LINK_SELECTORS = [
    "a[href*='/job-detail/']",
    "a[data-cy='card-title-link']",
    "a[href*='/jobs/detail/']",
]

LOGIN_EMAIL_SELECTORS = [
    "input[type='email']",
    "input[name='email']",
    "input[id*='email' i]",
    "input[autocomplete='email']",
]

LOGIN_PASSWORD_SELECTORS = [
    "input[type='password']",
    "input[name='password']",
]

LOGIN_CONTINUE_SELECTORS = [
    "button[type='submit']",
    "button:has-text('Continue')",
    "button:has-text('Next')",
    "button:has-text('Sign in')",
    "button:has-text('Log in')",
    "button:has-text('Login')",
]


def setup_logger() -> logging.Logger:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    _LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("dice_scraper")
    log.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-7s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    log.handlers.clear()

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    log.addHandler(ch)

    log_file = _LOG_DIR / f"staffing_dice_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log"
    fh = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    log.addHandler(fh)
    log.info("Log file: %s", log_file)

    for child in ("staffing_scraper",):
        child_log = logging.getLogger(child)
        child_log.setLevel(logging.DEBUG)
        child_log.handlers.clear()
        child_log.addHandler(ch)
        child_log.addHandler(fh)
        child_log.propagate = False

    return log


def load_dice_credentials() -> dict[str, Any]:
    if not _CREDENTIALS_PATH.is_file():
        return {}
    try:
        return json.loads(_CREDENTIALS_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read %s: %s", _CREDENTIALS_PATH.name, exc)
        return {}


def credentials_configured(creds: dict[str, Any]) -> bool:
    login = creds.get("login") or {}
    email = (login.get("email") or "").strip()
    password = (login.get("password") or "").strip()
    if not email or not password:
        return False
    if "YOUR_EMAIL" in email or "YOUR_PASSWORD" in password:
        return False
    return True


def load_state() -> dict[str, Any]:
    if not _STATE_PATH.is_file():
        return {"page": 1}
    try:
        return json.loads(_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"page": 1}


def save_state(state: dict[str, Any]) -> None:
    _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now().isoformat(timespec="seconds")
    _STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def google_query_for_employer(name: str) -> str:
    return f"{name.strip()} USA staffing"


def dice_notes(employer_name: str) -> str:
    return f"dice_employer:{employer_name.strip()}"


def normalize_employer_name(raw: str) -> str:
    text = re.sub(r"\s+", " ", (raw or "").strip())
    text = text.strip("•|-–—")
    if len(text) < 2:
        return ""
    lowered = text.lower()
    skip = {
        "sponsored",
        "easy apply",
        "contract",
        "full-time",
        "third party",
        "remote",
        "today",
        "view details",
    }
    if lowered in skip:
        return ""
    if re.match(r"^\d+d?\s+ago$", lowered):
        return ""
    return text


async def _fill_first_visible(page: Page, selectors: list[str], value: str) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible(timeout=2000):
                await loc.fill(value, timeout=5000)
                return True
        except Exception:
            continue
    return False


async def _click_first_visible(page: Page, selectors: list[str]) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible(timeout=2000):
                await loc.click(timeout=5000)
                return True
        except Exception:
            continue
    return False


async def login_to_dice(page: Page, creds: dict[str, Any]) -> bool:
    if not credentials_configured(creds):
        logger.info("Dice credentials not configured — continuing with public job search.")
        return False

    login_url = (creds.get("login_url") or "https://www.dice.com/dashboard/login").strip()
    login = creds.get("login") or {}
    email = login["email"].strip()
    password = login["password"]

    logger.info("Logging in to Dice (%s)...", login_url)
    await page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
    if await check_for_captcha(page):
        logger.warning("CAPTCHA detected on Dice login page. Skipping login.")
        return False
    await dismiss_page_obstructions(page)
    await page.wait_for_timeout(2000)

    if not await _fill_first_visible(page, LOGIN_EMAIL_SELECTORS, email):
        logger.warning("Could not find Dice email field — skipping login.")
        return False

    # Dice often uses email-first, then password on a second step.
    if not await _fill_first_visible(page, LOGIN_PASSWORD_SELECTORS, password):
        if not await _click_first_visible(page, LOGIN_CONTINUE_SELECTORS):
            logger.warning("Could not advance Dice login after email — skipping login.")
            return False
        await page.wait_for_timeout(2000)
        await dismiss_page_obstructions(page)
        if not await _fill_first_visible(page, LOGIN_PASSWORD_SELECTORS, password):
            logger.warning("Could not find Dice password field — skipping login.")
            return False

    if not await _click_first_visible(page, LOGIN_CONTINUE_SELECTORS):
        logger.warning("Could not find Dice login submit button — skipping login.")
        return False

    try:
        # Wait up to 15 seconds for the URL to change (no longer containing 'login')
        await page.wait_for_url(lambda u: "login" not in u.lower(), timeout=15_000)
    except Exception:
        try:
            await page.wait_for_load_state("networkidle", timeout=5_000)
        except Exception:
            pass
    await dismiss_page_obstructions(page)

    if "login" in page.url.lower():
        logger.warning("Dice login may have failed (still on login page).")
        return False

    logger.info("Dice login successful.")
    return True


async def _extract_company_from_page(page: Page) -> str:
    for sel in COMPANY_SELECTORS:
        try:
            loc = page.locator(sel).first
            if await loc.count() == 0:
                continue
            text = normalize_employer_name(await loc.inner_text(timeout=3000))
            if text:
                return text
        except Exception:
            continue
    return ""


async def _collect_job_links(page: Page, limit: int) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for sel in JOB_LINK_SELECTORS:
        try:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                if len(links) >= limit:
                    break
                href = await loc.nth(i).get_attribute("href")
                if not href:
                    continue
                full = urljoin(page.url, href.split("?")[0])
                if full in seen:
                    continue
                if "/job-detail/" not in full and "/jobs/detail/" not in full:
                    continue
                seen.add(full)
                links.append(full)
        except Exception:
            continue
        if links:
            break
    return links


async def _collect_companies_from_listing(page: Page) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()

    for sel in COMPANY_SELECTORS:
        try:
            loc = page.locator(sel)
            count = await loc.count()
            for i in range(count):
                text = normalize_employer_name(await loc.nth(i).inner_text(timeout=2000))
                if not text:
                    continue
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)
                names.append(text)
        except Exception:
            continue
        if names:
            break

    return names


async def collect_dice_employers(
    page: Page,
    db: StaffingDB,
    *,
    limit: int,
    max_pages: int = 5,
) -> list[str]:
    state = load_state()
    
    # Select random technology and location
    query = random.choice(DICE_TECHNOLOGY_KEYWORDS)
    location = random.choice(DICE_LOCATIONS)
    state_key = f"{query}||{location}"
    
    pages_state = state.get("pages") or {}
    if not isinstance(pages_state, dict):
        pages_state = {}
        
    page_num = max(1, int(pages_state.get(state_key) or 1))
    logger.info("Selected random Dice search: '%s' in '%s' (starting page: %s)", query, location, page_num)
    
    employers: list[str] = []
    pages_tried = 0
    
    while len(employers) < limit and pages_tried < max_pages:
        jobs_url = get_dice_jobs_url(query, location, page_num)
        logger.info("Dice jobs page %s — %s", page_num, jobs_url)
        await page.goto(jobs_url, wait_until="domcontentloaded", timeout=60_000)
        if await check_for_captcha(page):
            logger.warning("CAPTCHA detected on Dice jobs list page. Skipping page.")
            break
        await dismiss_page_obstructions(page)
        try:
            await page.wait_for_load_state("networkidle", timeout=20_000)
        except Exception:
            await page.wait_for_timeout(2500)
        await dismiss_page_obstructions(page)

        listing_names = await _collect_companies_from_listing(page)
        
        # Check if the page has no results at all
        job_links = []
        if not listing_names:
            job_links = await _collect_job_links(page, limit=30)
            if not job_links:
                logger.info("No jobs found on page %s for query '%s' in '%s'. Resetting search to page 1.", page_num, query, location)
                page_num = 1
                break
                
        for name in listing_names:
            if len(employers) >= limit:
                break
            if db.dice_employer_processed(name):
                logger.info("Skip already processed Dice employer: %s", name)
                continue
            employers.append(name)
            logger.info("Dice employer (listing): %s", name)

        if len(employers) < limit:
            if not job_links:
                job_links = await _collect_job_links(page, limit=30)
            logger.info("  Opening %s job detail page(s) for employer names...", len(job_links))
            for job_url in job_links:
                if len(employers) >= limit:
                    break
                try:
                    await page.goto(job_url, wait_until="domcontentloaded", timeout=45_000)
                    if await check_for_captcha(page):
                        logger.warning("CAPTCHA detected on Dice job detail page: %s", job_url)
                        continue
                    await dismiss_page_obstructions(page)
                    await page.wait_for_timeout(1500)
                    name = await _extract_company_from_page(page)
                    if not name:
                        continue
                    if db.dice_employer_processed(name):
                        logger.info("Skip already processed Dice employer: %s", name)
                        continue
                    if name.lower() in {e.lower() for e in employers}:
                        continue
                    employers.append(name)
                    logger.info("Dice employer (job detail): %s", name)
                except Exception as exc:
                    logger.debug("Job detail scrape failed %s: %s", job_url, exc)

        page_num += 1
        pages_tried += 1

    # Save state back
    pages_state[state_key] = page_num
    state["pages"] = pages_state
    state["last_query"] = query
    state["last_location"] = location
    state["page"] = page_num  # Keep top-level compatibility
    save_state(state)
    
    return employers[:limit]


async def resolve_employer_website(page: Page, employer_name: str) -> dict[str, str] | None:
    query = google_query_for_employer(employer_name)
    results = await google_search_urls(page, query, limit=8)
    for result in results:
        domain = result["domain"]
        if domain.endswith("dice.com"):
            continue
        if domain.startswith("dice.employer."):
            continue
        return result
    return None


async def process_employer(
    page: Page,
    db: StaffingDB,
    employer_name: str,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "employer": employer_name,
        "status": "pending",
        "website": "",
        "domain": "",
        "emails": [],
    }
    notes = dice_notes(employer_name)

    logger.info("=== Employer: %s ===", employer_name)
    website_result = await resolve_employer_website(page, employer_name)

    if not website_result:
        logger.info("  No website found via Google.")
        company_id = db.upsert_company(
            name=employer_name,
            website="",
            domain=dice_employer_domain(employer_name),
            search_query_id=None,
            industry=_INDUSTRY,
            email_status="no_website",
            notes=notes,
            scrape_source=SCRAPE_SOURCE_DICE,
        )
        if company_id:
            db.mark_company_no_website(company_id)
        outcome["status"] = "no_website"
        scrape_complete_beep()
        return outcome

    website = website_result["url"]
    domain = website_result["domain"]
    outcome["website"] = website
    outcome["domain"] = domain

    if db.domain_exists(domain):
        logger.info("  Website domain already in database: %s", domain)
        row = db.conn.execute(
            "SELECT id, email_status FROM companies WHERE domain = ?",
            (domain,),
        ).fetchone()
        company_id = int(row["id"]) if row else None
        if company_id:
            db.mark_company_scrape_source(company_id, SCRAPE_SOURCE_DICE)
        if row and row["email_status"] == "found":
            outcome["status"] = "already_known"
            logger.info("  Email already on file for this domain — skipping scrape.")
            scrape_complete_beep()
            return outcome
    else:
        company_id = db.upsert_company(
            name=employer_name,
            website=website,
            domain=domain,
            search_query_id=None,
            industry=_INDUSTRY,
            notes=notes,
            scrape_source=SCRAPE_SOURCE_DICE,
        )

    if not company_id:
        outcome["status"] = "db_error"
        scrape_complete_beep()
        return outcome

    logger.info("  Website: %s (%s)", website_result.get("title") or employer_name, website)
    emails, source_page, email_notes = await scrape_company_emails(page, website)
    if emails:
        found: list[str] = []
        for email in emails:
            if db.add_company_email(company_id, email, source_page):
                found.append(email)
                logger.info("  Email found: %s", email)
        outcome["emails"] = found
        outcome["status"] = "found" if found else "email_exists"
    else:
        db.mark_company_no_email(company_id)
        outcome["status"] = "no_email"
        logger.info("  No email found (%s).", email_notes or "no @ on page")

    scrape_complete_beep()
    return outcome


async def run_dice_scrape(
    db: StaffingDB,
    *,
    limit: int = _DEFAULT_LIMIT,
    browser: str = "auto",
    login: bool = True,
) -> dict[str, Any]:
    limit = max(1, int(limit or _DEFAULT_LIMIT))
    creds = load_dice_credentials()
    stats: dict[str, Any] = {
        "employers_target": limit,
        "employers_collected": 0,
        "processed": 0,
        "found_email": 0,
        "no_email": 0,
        "no_website": 0,
        "browser_used": "",
        "outcomes": [],
    }

    async with async_playwright() as playwright:
        context, browser_label = await launch_context(playwright, browser)
        stats["browser_used"] = browser_label
        page = await context.new_page()
        page.set_default_timeout(45_000)

        if login:
            await login_to_dice(page, creds)

        employers = await collect_dice_employers(page, db, limit=limit)
        stats["employers_collected"] = len(employers)

        if not employers:
            logger.warning("No new Dice employers found this run.")
            await context.close()
            return stats

        for idx, employer_name in enumerate(employers, 1):
            logger.info(
                "[Dice %s/%s | Left: %s | Found Email: %s] Processing %s...",
                idx,
                len(employers),
                len(employers) - idx,
                stats["found_email"],
                employer_name,
            )
            outcome = await process_employer(page, db, employer_name)
            stats["outcomes"].append(outcome)
            stats["processed"] += 1
            status = outcome.get("status")
            if status == "found" or status == "email_exists":
                stats["found_email"] += 1
            elif status == "no_email":
                stats["no_email"] += 1
            elif status == "no_website":
                stats["no_website"] += 1

        await context.close()

    logger.info(
        "Dice scrape complete: %s processed, %s with email, %s no email, %s no website.",
        stats["processed"],
        stats["found_email"],
        stats["no_email"],
        stats["no_website"],
    )
    return stats


def dice_scrape_sync(db: StaffingDB, **kwargs: Any) -> dict[str, Any]:
    return asyncio.run(run_dice_scrape(db, **kwargs))


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape Dice employers and find emails via Google.")
    parser.add_argument(
        "--limit",
        type=int,
        default=_DEFAULT_LIMIT,
        help="Number of new Dice employers to process per run (default: 5).",
    )
    parser.add_argument("--browser", default="auto", help="Browser: auto, chrome, chromium, firefox.")
    parser.add_argument("--no-login", action="store_true", help="Skip Dice login even if credentials exist.")
    args = parser.parse_args()

    setup_logger()
    db = StaffingDB()
    try:
        stats = dice_scrape_sync(
            db,
            limit=args.limit,
            browser=args.browser,
            login=not args.no_login,
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
