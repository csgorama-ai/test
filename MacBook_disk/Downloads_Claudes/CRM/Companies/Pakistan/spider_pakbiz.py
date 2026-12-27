import sqlite3
import requests
import re
from datetime import datetime
from urllib.parse import urlparse
import concurrent.futures

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db"

def extract_domain(url):
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain.lower()
    except:
        return ""

def scrape_page(page_num):
    url = f"https://www.pakbiz.com/companies/?page={page_num}"
    headers = {'User-Agent': 'Mozilla/5.0', 'Accept-Encoding': 'gzip, deflate'}
    companies = []
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            # Simple regex to catch all hrefs on the page
            links = re.findall(r'href=[\'"](http[^\'"]+)[\'"]', r.text)
            for link in links:
                domain = extract_domain(link)
                # Filter out socials and the directory itself
                if domain and 'pakbiz' not in domain and 'facebook' not in domain and 'twitter' not in domain and 'linkedin' not in domain:
                    companies.append(link)
    except Exception:
        pass
    return companies

def main():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting massive multi-threaded web crawler for Pakistan...")
    all_links = set()
    
    # Scrape 500 pages concurrently
    pages_to_scrape = range(1, 501)
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        futures = {executor.submit(scrape_page, p): p for p in pages_to_scrape}
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            all_links.update(result)
            if len(all_links) >= 5000:
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Reached target of 5000+ companies. Stopping crawler.")
                break
                
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Crawler finished. Total unique company links extracted: {len(all_links)}")
    
    # Insert into DB
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    count = 0
    unique_domains = set()
    
    for link in all_links:
        domain = extract_domain(link)
        if domain not in unique_domains:
            unique_domains.add(domain)
            cursor.execute("SELECT 1 FROM companies WHERE website LIKE ?", (f"%{domain}%",))
            if not cursor.fetchone():
                # We don't have exact company names from bulk link scraping, so we use domain
                name = domain.split('.')[0].title()
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, 'General', ?, 'WebCrawler - pakbiz')
                """, (name, link))
                count += 1
                
    conn.commit()
    conn.close()
    
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {count} new companies into Pakistan database.")

if __name__ == "__main__":
    main()
