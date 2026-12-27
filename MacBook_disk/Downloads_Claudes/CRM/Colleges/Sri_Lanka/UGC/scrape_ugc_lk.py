import sys
import os
import re
import asyncio
from urllib.parse import urljoin
from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

# Add shared_utils to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from shared_utils import scraper_core
from shared_utils import database_core

COUNTRY = "Sri Lanka"
SOURCE = "UGC_Sri_Lanka"
BASE_URL = "https://www.ugc.ac.lk"
# Real UGC directory (Joomla com_university). Site often returns HTTP 500 but still serves HTML.
UNIVERSITIES_URL = f"{BASE_URL}/index.php?option=com_university&view=list&Itemid=25&lang=en"
INSTITUTES_URL = f"{BASE_URL}/index.php?option=com_university&view=institutes&Itemid=27&lang=en"


def _city_from_address(address: str) -> str:
    if not address:
        return "Unknown"
    text = re.sub(r"\s+", " ", address).strip()
    text = re.sub(r",?\s*Sri Lanka\.?$", "", text, flags=re.I).strip(" .,")
    text = re.sub(r"#?\d+", "", text)
    parts = [p.strip(" .#") for p in text.split(",") if p.strip(" .#")]
    if not parts:
        return "Unknown"
    return parts[-1] or "Unknown"


async def extract_list_entries(page: Page, inst_type: str) -> list:
    """
    List markup (verified from live HTML):
      <td width="93%">
        <span class="Tips2" ...>
          <a href="/index.php?option=com_university&id=N&view=single&...">University Name</a>
        </span>
      </td>
    Logo cells use width="5%" and contain only an <img>, so we take text links in width="93%".
    """
    entries = []
    seen = set()
    links = await page.query_selector_all('td[width="93%"] a[href*="option=com_university"][href*="view=single"]')
    for link in links:
        try:
            name = re.sub(r"\s+", " ", (await link.inner_text())).strip()
            href = await link.get_attribute("href")
            if not name or not href:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            entries.append({
                "name": name,
                "detail_url": urljoin(BASE_URL, href.replace("&amp;", "&")),
                "affiliation": "UGC Sri Lanka",
                "type": inst_type,
            })
        except Exception:
            continue
    return entries


async def enrich_from_detail(page: Page, entry: dict, logger) -> dict:
    """
    Detail markup (verified from University of Colombo):
      <h2>University of Colombo</h2>
      'College House', 94, ... Colombo 03. Sri Lanka<br />
      <a href="http://www.cmb.ac.lk/">http://www.cmb.ac.lk/</a>
    """
    city = "Unknown"
    website = entry.get("detail_url", "")
    try:
        logger.info(f"Detail: {entry['name']}")
        await page.goto(entry["detail_url"], timeout=60000, wait_until="domcontentloaded")
        await scraper_core.human_sleep(1.0, 2.0, "Detail settle", logger)

        # Official site: first external http(s) link in the header cell next to the logo/title
        site_el = await page.query_selector('td[align="left"] a[href^="http"]')
        if site_el:
            href = (await site_el.get_attribute("href") or "").strip()
            if href and "ugc.ac.lk" not in href:
                website = href

        # Address is text in the same cell as h2
        cell = await page.query_selector('td[align="left"][valign="top"]')
        if cell:
            raw = (await cell.inner_text()).strip()
            # Drop the title line, keep address block before any "Faculties"
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            if lines and lines[0].lower() == entry["name"].lower():
                lines = lines[1:]
            address_lines = []
            for ln in lines:
                if ln.lower().startswith("faculties") or ln.lower().startswith("http"):
                    break
                address_lines.append(ln)
            city = _city_from_address(" ".join(address_lines))
    except Exception as e:
        logger.error(f"Detail failed for {entry['name']}: {e}")

    return {
        "name": entry["name"],
        "city": city,
        "website": website,
        "affiliation": entry["affiliation"],
        "type": entry["type"],
    }


async def main():
    parser = scraper_core.get_base_args()
    args = parser.parse_args()

    logger = scraper_core.setup_logger(SOURCE, log_file="scrape_ugc_lk.log")
    logger.info(f"Starting {SOURCE} scraper for {COUNTRY}. Limit: {args.limit}")

    db_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/sri_lanka/colleges_srilanka.db"
    conn = database_core.init_db(db_path)

    scraped_count = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        page = await context.new_page()

        try:
            list_sources = [
                (UNIVERSITIES_URL, "State University"),
                (INSTITUTES_URL, "Higher Educational Institute"),
            ]
            all_entries = []

            for list_url, inst_type in list_sources:
                logger.info(f"Navigating to {list_url}")
                # Site frequently answers with HTTP 500 while still returning the directory HTML.
                await page.goto(list_url, timeout=60000, wait_until="domcontentloaded")

                html = await page.content()
                if scraper_core.is_captcha_blocked(html):
                    logger.error("CAPTCHA detected on initial load. Exiting to avoid ban.")
                    scraper_core.announce("Captcha detected. Scraper stopped.", logger)
                    return

                await scraper_core.human_sleep(args.delay_min, args.delay_max, "Letting list page load", logger)
                entries = await extract_list_entries(page, inst_type)
                logger.info(f"Found {len(entries)} {inst_type} entries on list page.")
                all_entries.extend(entries)

            logger.info(f"Total list entries: {len(all_entries)}")

            for entry in all_entries:
                if scraped_count >= args.limit:
                    break

                college = await enrich_from_detail(page, entry, logger)
                success = database_core.insert_college(
                    conn,
                    COUNTRY,
                    college["name"],
                    college["city"],
                    college["website"],
                    college["affiliation"],
                    college["type"],
                    SOURCE,
                )

                if success:
                    scraped_count += 1
                    logger.info(
                        f"[{scraped_count}/{args.limit}] Saved: {college['name']} "
                        f"({college['city']}) | {college['website']}"
                    )

                    if scraped_count % args.announce_every == 0:
                        scraper_core.announce(f"{scraped_count} colleges scraped in {COUNTRY}", logger)

                    await scraper_core.human_sleep(args.delay_min, args.delay_max, "Pause between colleges", logger)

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
