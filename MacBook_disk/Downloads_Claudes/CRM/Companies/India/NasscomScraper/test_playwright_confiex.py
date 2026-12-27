from playwright.sync_api import sync_playwright
import re

url = "https://confiexdataroom.com"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto(url, wait_until="networkidle", timeout=15000)
    html = page.content()
    
    # regex from playwright_scraper
    EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    emails = set(re.findall(EMAIL_REGEX, html))
    
    print("Found exact regex matches:", emails)
    
    # Try stripping tags and whitespaces
    stripped = re.sub(r'<[^>]+>', '', html)
    stripped = re.sub(r'\s+', '', stripped)
    
    emails2 = set(re.findall(EMAIL_REGEX, stripped))
    print("Found after stripping:", emails2)
    
    browser.close()
