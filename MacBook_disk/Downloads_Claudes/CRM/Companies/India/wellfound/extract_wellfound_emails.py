"""
Visit company websites from wellfound.db and collect emails.

Run after scrape_wellfound.py / run_wellfound_scraper.bat:
  python extract_wellfound_emails.py
  run_extract_emails.bat
"""

import re
import argparse
import httpx
from urllib.parse import urlparse, urljoin
import asyncio
import logging
import os
import sys
from datetime import datetime

EMAIL_REGEX = re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+')

def setup_logger():
    os.makedirs('logs', exist_ok=True)
    timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    log_file = os.path.join('logs', f'extract_emails_{timestamp}.log')
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger()

# Pages that might contain emails
PROBE_PATHS = ['/', '/contact', '/contact-us', '/about', '/about-us']

async def fetch_page(client, url):
    try:
        response = await client.get(url, timeout=10.0, follow_redirects=True)
        if response.status_code == 200:
            return response.text
    except Exception as e:
        pass
    return None

def extract_emails_from_html(html):
    emails = set(EMAIL_REGEX.findall(html))
    # Basic filtering to remove image extensions masquerading as emails
    valid_emails = set()
    for email in emails:
        ext = email.split('.')[-1].lower()
        if ext not in ['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp']:
            valid_emails.add(email)
    return valid_emails

async def process_company(client, name, website):
    if not website or not str(website).strip():
        return None
    if not website.startswith('http'):
        website = 'http://' + website
        
    found_emails = set()
    
    parsed_url = urlparse(website)
    base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
    
    for path in PROBE_PATHS:
        target_url = urljoin(base_url, path)
        html = await fetch_page(client, target_url)
        if html:
            # Check for Cloudflare/Captcha blocks
            html_lower = html.lower()
            if "verify you are human" in html_lower or "one more step before you proceed" in html_lower or "cloudflare" in html_lower and "challenge-platform" in html_lower:
                return "CAPTCHA"
                
            emails = extract_emails_from_html(html)
            if emails:
                found_emails.update(emails)
                
    # Filter emails by the website's domain
    domain = urlparse(website).netloc.lower()
    if domain.startswith('www.'):
        domain = domain[4:]
        
    final_emails = set()
    for email in found_emails:
        email_domain = email.split('@')[-1].lower()
        if email_domain == domain:
            final_emails.add(email)
            
    return list(final_emails)

async def main(delay_min: float = 4.0, delay_max: float = 12.0, captcha_backoff: float = 300.0):
    import random
    import database
    
    logger = setup_logger()
    
    conn = database.init_db()
    startups = database.get_pending_companies(conn)
    total = len(startups)
    logger.info(f"Loaded {total} pending startups from DB")
    
    if total == 0:
        logger.info("No pending startups to process.")
        conn.close()
        return

    scripts_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "python_scripts")
    )
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from console_progress import ConsoleProgress, ConsoleProgressLogHandler

    progress = ConsoleProgress(total, label="Wellfound Emails")
    for h in list(logger.handlers):
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
            logger.removeHandler(h)
    logger.addHandler(ConsoleProgressLogHandler(progress))
    
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }
    
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        for idx, startup in enumerate(startups, 1):
            logger.info(f"[{idx}/{total}] Processing: {startup['name']} ({startup['website']})")
            if not startup['website']:
                logger.info(" -> No website on file; skipping email scrape.")
                database.mark_company_status(conn, startup['id'], 'done')
                progress.record_done()
                continue
            result = await process_company(client, startup['name'], startup['website'])
            
            if result == "CAPTCHA":
                logger.warning(
                    f" -> Captcha/Cloudflare on company site. Marking + sleeping {captcha_backoff:.0f}s."
                )
                database.mark_captcha(conn, startup['id'])
                await asyncio.sleep(captcha_backoff)
            elif result:
                logger.info(f" -> Success! Found {len(result)} emails: {', '.join(result)}")
                database.insert_emails(conn, startup['id'], result)
                database.mark_company_status(conn, startup['id'], 'done')
            else:
                logger.info(f" -> Still 0 emails found.")
                database.mark_company_status(conn, startup['id'], 'done')

            pause = random.uniform(delay_min, delay_max)
            logger.info(f"Cool-down {pause:.1f}s before next company site...")
            await asyncio.sleep(pause)
            progress.record_done()
            
    logger.info(f"Extraction complete! Results saved to wellfound.db")
    conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay-min", type=float, default=4.0)
    parser.add_argument("--delay-max", type=float, default=12.0)
    parser.add_argument(
        "--captcha-backoff",
        type=float,
        default=300.0,
        help="Seconds to wait after hitting a captcha on a company site",
    )
    args = parser.parse_args()
    
    asyncio.run(main(args.delay_min, args.delay_max, args.captcha_backoff))
