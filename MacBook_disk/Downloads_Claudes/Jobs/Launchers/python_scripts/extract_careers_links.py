import asyncio
import sqlite3
import logging
import sys
import re
import os
import argparse
from pathlib import Path
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', handlers=[logging.StreamHandler(sys.stdout)])
logger = logging.getLogger('careers_enricher')

# Common Applicant Tracking Systems (ATS) and job portal domains
ATS_DOMAINS = [
    'greenhouse.io', 'lever.co', 'workday.com', 'bamboohr.com', 'workable.com', 
    'ashbyhq.com', 'recruitee.com', 'freshteam.com', 'smartrecruiters.com', 
    'jobvite.com', 'icims.com', 'taleo.net', 'breezy.hr', 'teamtailor.com', 
    'personio.com', 'join.com', 'careers-page.com', 'applytojob.com', 
    'myworkdayjobs.com', 'successfactors.com', 'brassring.com', 'jobadder.com'
]

# Common path and subdomain patterns across different languages (English, Norwegian, German, French, etc.)
# We omit the leading slash so we can catch subdomains like 'careers.amgen.com' as well as paths like '/careers'
CAREER_PATHS = [
    'career', 'job', 'vacanc', 'join-us', 'work-with-us', 'join-our', 
    'karriere', 'stellen', 'emplois', 'trabajo', 'ledige-stillinger', 'working-at', 'opportunit'
]

async def accept_cookies(page):
    """Attempt to click common 'Accept Cookies' buttons and Consent Management Platforms."""
    
    # 1. Direct CSS Selectors for major Cookie Platforms (OneTrust, Cookiebot, UserCentrics, etc.)
    cmp_selectors = [
        '#onetrust-accept-btn-handler',              # OneTrust (used by Amgen and many enterprise sites)
        '.CybotCookiebotDialogBodyButtonAccept',     # Cookiebot
        'button[data-testid="uc-accept-all-button"]',# UserCentrics
        '#cookie_action_close_header',               # Cookie Law Info
        '.cookie-banner-accept-button'
    ]
    
    try:
        for selector in cmp_selectors:
            el = page.locator(selector).first
            if await el.is_visible(timeout=100):
                await el.click(timeout=1000)
                await page.wait_for_timeout(500)
                return
    except Exception:
        pass

    # 2. Heuristic text-based clicking (fallback)
    accept_texts = [
        'accept all', 'allow all', 'accept', 'agree', 'got it', 
        'aksepter', 'godta', 'godkjenn',  # Norwegian
        'zustimmen', 'akzeptieren',       # German
        'accepter', 'tout accepter',      # French
        'aceptar'                         # Spanish
    ]
    try:
        for text in accept_texts:
            # We look for button, a, or div with button-like roles containing the exact text
            elements = await page.locator(f"button:has-text('{text}'), a:has-text('{text}'), div[role='button']:has-text('{text}')").all()
            for el in elements:
                if await el.is_visible():
                    await el.click(timeout=1000)
                    await page.wait_for_timeout(500)
                    return
    except Exception:
        pass

async def extract_careers_url(page, website: str) -> str:
    try:
        await page.goto(website, wait_until="domcontentloaded", timeout=15000)
        
        # 1. Handle user requests: accept cookies
        await accept_cookies(page)

        # 2. SEARCH JSON FIRST: Inspect embedded JSON data (ld+json, __NEXT_DATA__, siteNavigationElement, etc.)
        try:
            json_scripts = await page.eval_on_selector_all(
                "script[type='application/ld+json'], script[type='application/json'], script[id='__NEXT_DATA__']",
                "els => els.map(e => e.textContent || '')"
            )
            for raw_json in json_scripts:
                if not raw_json or len(raw_json) < 10:
                    continue
                # Quick regex search for any URLs inside the JSON string
                extracted_urls = re.findall(r'https?://[^\s"\'\\<>]+', raw_json)
                for u in extracted_urls:
                    u_lower = u.lower()
                    if any(ats in u_lower for ats in ATS_DOMAINS):
                        return u  # High-confidence ATS link found directly in JSON!
                    if any(path in u_lower for path in CAREER_PATHS):
                        return u  # Career path link found directly in JSON!
        except Exception:
            pass

        # 3. Extract all links from the page DOM (HTML Fallback)
        links = await page.eval_on_selector_all(
            "a", 
            "els => els.map(e => ({text: (e.innerText || '').toLowerCase().trim(), href: e.href || ''}))"
        )

        CAREER_KEYWORDS = [
            'career', 'job', 'vacanc', 'apply', 'work with us', 'join us', 'join our team', 
            'karriere', 'stellen', 'emplois', 'trabajo', 'ledige stillinger', 'opportunit'
        ]

        candidates = []
        for link in links:
            href = link.get('href', '').lower()
            text = link.get('text', '')

            if not href or href.startswith('javascript') or href.startswith('mailto') or href.startswith('tel'):
                continue

            # Check for external ATS domains
            if any(ats in href for ats in ATS_DOMAINS):
                return link.get('href') # Immediate highly-confident match

            # Check if the URL path contains career-related words
            if any(path in href for path in CAREER_PATHS):
                candidates.append(link.get('href'))
                continue
                
            # NEW: Check if the visible Menu Text contains career keywords
            if any(kw in text for kw in CAREER_KEYWORDS):
                candidates.append(link.get('href'))

        if candidates:
            # Return the shortest URL as it is usually the main index page (e.g., /careers instead of /careers/job-123)
            return sorted(candidates, key=len)[0]

    except Exception as e:
        logger.debug(f"Error fetching {website}: {e}")
    
    return ""

async def process_database(db_path: str):
    path = Path(db_path)
    if not path.exists():
        logger.error(f"Database not found: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Determine the target table (sponsors or employers)
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [r[0] for r in cursor.fetchall()]
    
    target_table = None
    for t in tables:
        if t.endswith('_sponsors') or t == 'h1b_employers' or t == 'canada_sponsors' or t == 'employers':
            target_table = t
            break
            
    if not target_table:
        logger.error(f"Could not find a valid sponsor table in {db_path}")
        return

    # Fetch rows where we have a website but NO careers_url
    cursor.execute(f"SELECT id, company_name, website FROM {target_table} WHERE website IS NOT NULL AND website != '' AND website != 'NOT_FOUND' AND (careers_url IS NULL OR careers_url = '')")
    pending = cursor.fetchall()
    
    if not pending:
        logger.info(f"No pending websites for careers extraction in {target_table}.")
        conn.close()
        return

    logger.info(f"Loaded {len(pending)} pending websites in {db_path} for careers extraction.")

    async with async_playwright() as p:
        # User explicitly requested granting location and other permissions
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            geolocation={"latitude": 51.5074, "longitude": -0.1278}, # Generic lat/long
            permissions=["geolocation", "notifications"] # Grant permissions automatically
        )
        page = await context.new_page()

        for idx, (org_id, org_name, website) in enumerate(pending, 1):
            logger.info(f"[{idx}/{len(pending)}] Scanning menus for: {org_name} ({website})")
            
            careers_url = await extract_careers_url(page, website)
            
            if careers_url:
                logger.info(f"  [+] FOUND CAREERS LINK: {careers_url}")
                try:
                    cursor.execute(f"UPDATE {target_table} SET careers_url = ? WHERE id = ?", (careers_url, org_id))
                    conn.commit()
                except Exception as e:
                    logger.error(f"  [-] Database update failed: {e}")
            else:
                logger.info(f"  [-] No distinct careers link found in menus")
                # Mark as NOT_FOUND to avoid infinite loops on re-runs
                try:
                    cursor.execute(f"UPDATE {target_table} SET careers_url = 'NOT_FOUND' WHERE id = ?", (org_id,))
                    conn.commit()
                except Exception:
                    pass

        await browser.close()
    conn.close()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Extract Career/Jobs links from previously scraped websites.")
    parser.add_argument("db_path", help="Path to the SQLite database")
    args = parser.parse_args()
    
    asyncio.run(process_database(args.db_path))
