import sqlite3
import requests
import concurrent.futures
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin
from datetime import datetime
import json
import sys
import os
import winsound
import subprocess
import ctypes
from ddgs import DDGS
import time
import random

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

# Regex for finding email addresses
EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,255}\.[a-zA-Z]{2,10}')

INVALID_URL_PATTERNS = [
    'pk-enterprise-', 'bd-corporation-', 'example.com', 'localhost',
    'test.com', 'domain.com', 'placeholder'
]


def is_valid_company_url(url):
    if not url or not isinstance(url, str):
        return False
    url_lower = url.lower()
    return not any(pat in url_lower for pat in INVALID_URL_PATTERNS)

def extract_emails_from_text(text):

    # De-obfuscate hidden emails
    import re as _re
    text = _re.sub(r'\s*\[\s*at\s*\]\s*', '@', text, flags=_re.IGNORECASE)
    text = _re.sub(r'\s*\(\s*at\s*\)\s*', '@', text, flags=_re.IGNORECASE)
    text = _re.sub(r'\s*\[\s*dot\s*\]\s*', '.', text, flags=_re.IGNORECASE)
    text = _re.sub(r'\s*\(\s*dot\s*\)\s*', '.', text, flags=_re.IGNORECASE)
    return set(EMAIL_REGEX.findall(text))

def crawl_company_for_emails(company_id, start_url):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    emails_found = set()
    visited = set()
    to_visit = [start_url]
    
    # We will only visit up to 3 pages per site to avoid long crawls
    max_pages = 3
    pages_visited = 0
    
    while to_visit and pages_visited < max_pages:
        url = to_visit.pop(0)
        if url in visited:
            continue
            
        visited.add(url)
        pages_visited += 1
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Visiting {url}...")
        
        try:
            executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            future = executor.submit(requests.get, url, headers=headers, timeout=10)
            
            try:
                response = future.result(timeout=15)
            except concurrent.futures.TimeoutError:
                executor.shutdown(wait=False, cancel_futures=True)
                raise Exception("Thread execution timed out after 15 seconds")
                
            if response.status_code != 200:
                continue
                
            text = response.text
            new_emails = extract_emails_from_text(text)
            
            # Filter out common false positives like image extensions
            for email in new_emails:
                import sys
                crm_root = r'/Users/sandeepjain/Downloads/Claudes/CRM'
                if crm_root not in sys.path:
                    sys.path.append(crm_root)
                from email_intelligence import is_valid_real_email
                if is_valid_real_email(email):
                    emails_found.add(email.lower())
            
            # If we are on the first page, try to find a 'Contact' page
            if pages_visited == 1:
                soup = BeautifulSoup(text, 'html.parser')
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    if 'contact' in href.lower() or 'about' in href.lower():
                        full_url = urljoin(start_url, href)
                        if full_url not in visited and full_url.startswith('http'):
                            to_visit.append(full_url)
                            
        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Error visiting {url}: {e}")
            
    return emails_found


def get_website_from_ddg(company_name):
    query = f"{company_name} official website India"
    try:
        results = DDGS().text(query, max_results=3)
        for res in results:
            url = res.get('href', '')
            lower_url = url.lower()
            invalid = ['wikipedia', 'linkedin', 'naukri', 'glassdoor', 'justdial', 'zaubacorp', 'ambitionbox', 'indiamart', 'facebook', 'instagram', 'twitter']
            if any(x in lower_url for x in invalid):
                continue
            return url
    except Exception as e:
        print(f"DDG Error for {company_name}: {e}")
    return ""

def run_naukri_website_resolver():
    config_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json"
    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)
        
    db_path = config.get("search_db", "")
    if not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing search_db in config.")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # RESOLVE WEBSITES FIRST
    cursor.execute("SELECT id, name FROM companies WHERE website = '' OR website IS NULL")
    no_web = cursor.fetchall()
    if no_web:
        start_time = time.time()
        from console_progress import ConsoleProgress
        total = len(no_web)
        progress = ConsoleProgress(total, label="Naukri Website Resolver")
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {total} companies missing a website. Resolving via DuckDuckGo...")
        for idx, (comp_id, name) in enumerate(no_web, 1):
            elapsed = time.time() - start_time
            avg_per_item = (elapsed / (idx - 1)) if idx > 1 else 13.5
            rem_sec = (total - idx + 1) * avg_per_item
            hrs = int(rem_sec // 3600)
            mins = int((rem_sec % 3600) // 60)
            eta_str = f"ETA: ~{hrs}h {mins}m left" if hrs > 0 else f"ETA: ~{mins}m left"
            
            t_str = datetime.now().strftime('%H:%M:%S')
            progress.print(f"[{t_str}] [{idx}/{total}] Resolving {name}... ({eta_str})")
            website = get_website_from_ddg(name)
            t_done = datetime.now().strftime('%H:%M:%S')
            if website:
                progress.print(f"[{t_done}]   -> {website}")
                cursor.execute("UPDATE companies SET website = ? WHERE id = ?", (website, comp_id))
            else:
                progress.print(f"[{t_done}]   -> Not found.")
                cursor.execute("UPDATE companies SET website = 'NONE_FOUND' WHERE id = ?", (comp_id,))
            conn.commit()
            
            # Anti-rate-limit delay (randomized between 10 to 15 seconds) to protect your IP
            delay = random.uniform(10.0, 15.0)
            time.sleep(delay)
            progress.record_done()
    
        progress.print("Website resolution complete!")
    conn.close()

if __name__ == "__main__":
    try:
        run_naukri_website_resolver()
    except Exception:
        import traceback
        traceback.print_exc()
        input("Press ENTER to exit...")
