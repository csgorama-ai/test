import sqlite3
import json
import argparse
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from datetime import datetime
import os
import sys
import winsound
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)


def extract_domain(url):
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain.lower()
    except:
        return ""

def get_wiki_companies(page_title):
    # Query Wikipedia API for the parsed HTML of the page
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "parse",
        "page": page_title,
        "format": "json",
        "prop": "text",
        "redirects": True
    }
    
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36'}
        r = requests.get(url, params=params, headers=headers, timeout=15)
        data = r.json()
        if "parse" not in data:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Page '{page_title}' not found on Wikipedia.")
            return []
            
        html = data["parse"]["text"]["*"]
        soup = BeautifulSoup(html, "html.parser")
        
        companies = set()
        import re
        for table in soup.find_all('table', class_='wikitable'):
            headers = [th.text.strip().lower() for th in table.find_all(['th', 'td'])[:10]] # Get headers from first row
            name_idx = -1
            for i, h in enumerate(headers):
                if 'name' in h or 'company' in h or 'firm' in h:
                    name_idx = i
                    break
                    
            if name_idx == -1:
                name_idx = 0
                
            for row in table.find_all('tr')[1:]:
                cols = row.find_all(['th', 'td'])
                if len(cols) > name_idx:
                    name = cols[name_idx].text.strip()
                    name = re.sub(r'\[.*?\]', '', name)
                    if name and len(name) > 2 and not name.isdigit():
                        companies.add(name)
                        
        return list(companies)
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Wikipedia API Error: {e}")
        return []

def is_valid_company_domain(domain):
    invalid = ['facebook.com', 'linkedin.com', 'twitter.com', 'instagram.com', 'youtube.com', 'glassdoor', 'ambitionbox', 'naukri', 'justdial', 'wikipedia.org', 'indiamart', 'archive.org', 'bloomberg.com', 'reuters.com', 'nytimes.com']
    for inv in invalid:
        if inv in domain:
            return False
    return True

def main():
    if len(sys.argv) > 1:
        config_path = sys.argv[1]
    else:
        config_path = "scraper_config.json"
        
    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)

    pages = config.get("wiki_pages", [])
    if "wiki_page" in config and config["wiki_page"] not in pages:
        pages.append(config["wiki_page"])
        
    db_path = config.get("wiki_db", "")

    if not pages or not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing wiki_page(s) or wiki_db in config.")
        return
        
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    total_count = 0
    
    for page in pages:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting Wikipedia Scraper for page: '{page}'")
        
        companies_found = get_wiki_companies(page)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Scraped {len(companies_found)} companies from Wikipedia tables for '{page}'.")
        
        if not companies_found:
            continue
            
        count = 0
        from console_progress import ConsoleProgress
        progress = ConsoleProgress(len(companies_found), label="Wiki Scraper")
        for name in companies_found:
            cursor.execute("SELECT 1 FROM companies WHERE name = ?", (name,))
            if not cursor.fetchone():
                try:
                    cursor.execute("""
                        INSERT INTO companies (name, category, website, source_url)
                        VALUES (?, ?, ?, ?)
                    """, (name, 'Wiki Result', '', f"Wiki: {page}"))
                    count += 1
                except sqlite3.Error:
                    pass
            progress.record_done()
                    
        total_count += count
                    
    conn.commit()
    conn.close()
    
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {total_count} new unique companies into the database across all pages.")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        print("\n========================================================")
        traceback.print_exc()
        print("========================================================")
        input("\n[FATAL ERROR] The script crashed! Press Enter to close this window...")
