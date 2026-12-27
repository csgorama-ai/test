import sys
import os
import asyncio
from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

# Add shared_utils to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from shared_utils import scraper_core
from shared_utils import database_core

COUNTRY = "Nepal"
SOURCE = "Tribhuvan_University"
# Placeholder for the actual TU directory URL
TARGET_URL = "https://tribhuvan-university.edu.np/colleges"

async def extract_colleges_from_page(page: Page) -> list:
    """
    Dummy extraction logic. Inspect the DOM of Tribhuvan University to replace these selectors.
    """
    colleges = []
    # Generic placeholders
    rows = await page.query_selector_all("table tr, .college-card")
    
    for row in rows:
        try:
            name_el = await row.query_selector("h2, h3, a, td:first-child")
            if not name_el:
                continue
                
            name = (await name_el.inner_text()).strip()
            
            link_el = await row.query_selector("a")
            website = (await link_el.get_attribute("href")) if link_el else ""
            
            city_el = await row.query_selector(".city, td:nth-child(2)")
            city = (await city_el.inner_text()).strip() if city_el else "Unknown"
            
            if name:
                colleges.append({
                    "name": name,
                    "city": city,
                    "website": website,
                    "affiliation": "Tribhuvan University",
                    "type": "Affiliated College"
                })
        except Exception:
            continue
            
    return colleges

async def main():
    parser = scraper_core.get_base_args()
    args = parser.parse_args()
    
    logger = scraper_core.setup_logger(SOURCE, log_file="scrape_tu.log")
    logger.info(f"Starting {SOURCE} scraper for {COUNTRY}. Limit: {args.limit}")
    
    db_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/nepal/colleges_nepal.db"
    conn = database_core.init_db(db_path)
    
    scraped_count = 0
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        try:
            logger.info(f"Navigating to {TARGET_URL}")
            await page.goto(TARGET_URL, timeout=60000)
            
            html = await page.content()
            if scraper_core.is_captcha_blocked(html):
                logger.error("CAPTCHA detected on initial load. Exiting to avoid ban.")
                scraper_core.announce("Captcha detected. Scraper stopped.", logger)
                return
                
            await scraper_core.human_sleep(args.delay_min, args.delay_max, "Letting page load", logger)
            
            colleges = await extract_colleges_from_page(page)
            logger.info(f"Found {len(colleges)} potential college entries on the page.")
            
            for c in colleges:
                if scraped_count >= args.limit:
                    break
                    
                success = database_core.insert_college(
                    conn, COUNTRY, c["name"], c["city"], c["website"], c["affiliation"], c["type"], SOURCE
                )
                
                if success:
                    scraped_count += 1
                    logger.info(f"[{scraped_count}/{args.limit}] Saved: {c['name']} ({c['city']})")
                    
                    if scraped_count % args.announce_every == 0:
                        scraper_core.announce(f"{scraped_count} colleges scraped in {COUNTRY}", logger)
                        
                    await scraper_core.human_sleep(args.delay_min, args.delay_max, "Pause between processing", logger)
                    
        except PlaywrightTimeoutError:
            logger.error("Page load timed out.")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
        finally:
            await browser.close()
            conn.close()
            
    logger.info(f"Scrape completed. Total saved this session: {scraped_count}")

if __name__ == "__main__":
    asyncio.run(main())
