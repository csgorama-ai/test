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
                
            soup = BeautifulSoup(response.text, 'html.parser')
            if soup.body:
                text = soup.body.get_text(separator=' ')
                # De-obfuscate emails
                text = re.sub(r'\s*\[\s*at\s*\]\s*', '@', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\(\s*at\s*\)\s*', '@', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\[\s*dot\s*\]\s*', '.', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\(\s*dot\s*\)\s*', '.', text, flags=re.IGNORECASE)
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
                link_soup = BeautifulSoup(response.text, 'html.parser')
                for a in link_soup.find_all('a', href=True):
                    href = a['href']
                    if 'contact' in href.lower() or 'about' in href.lower():
                        full_url = urljoin(start_url, href)
                        if full_url not in visited and full_url.startswith('http'):
                            to_visit.append(full_url)
                            
        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Error visiting {url}: {e}")
            
    return emails_found

def run_naukri_email_scraper():
    config_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json"
    db_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Gulf/companies_gulf.db"
    if not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing search_db in config.")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # NOW SCRAPE EMAILS
    cursor.execute("""
        SELECT id, name, website FROM companies c
        WHERE website != '' AND website != 'NONE_FOUND' AND website IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM emails e WHERE e.company_id = c.id)
    """)
    companies = cursor.fetchall()
    total = len(companies)
    
    if total == 0:
        cursor.execute("SELECT COUNT(*) FROM companies WHERE website = '' OR website IS NULL")
        unresolved_count = cursor.fetchone()[0]
        if unresolved_count > 0:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {unresolved_count} Gulf companies missing website URLs.")
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting Website Resolver to fetch company domain websites...")
            conn.close()
            from naukrigulf_website_resolver import run_naukri_website_resolver
            run_naukri_website_resolver()
            
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, name, website FROM companies c
                WHERE website != '' AND website != 'NONE_FOUND' AND website IS NOT NULL 
                AND NOT EXISTS (SELECT 1 FROM emails e WHERE e.company_id = c.id)
            """)
            companies = cursor.fetchall()
            total = len(companies)

    from console_progress import ConsoleProgress
    progress = ConsoleProgress(total, label="NaukriGulf Email Scraper")
    progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {total} companies to scan for emails.")
    
    for idx, (comp_id, name, website) in enumerate(companies, 1):
        if not is_valid_company_url(website):
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total}] Skipping synthetic/invalid domain: {name} ({website})")
            cursor.execute("""
                INSERT INTO emails (company_id, email, source_page)
                VALUES (?, ?, ?)
            """, (comp_id, "NONE_FOUND", website))
            conn.commit()
            progress.record_done()
            continue

        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total}] Scanning {name} ({website})...")
        
        if not website.startswith('http'):
            website = 'http://' + website
            
        emails = crawl_company_for_emails(comp_id, website)
        
        if emails:
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Found emails: {', '.join(emails)}")
            for email in emails:
                cursor.execute("SELECT 1 FROM emails WHERE company_id = ? AND email = ?", (comp_id, email))
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO emails (company_id, email, source_page)
                        VALUES (?, ?, ?)
                    """, (comp_id, email, website))
            conn.commit()
        else:
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   No emails found for {name}.")
            cursor.execute("""
                INSERT INTO emails (company_id, email, source_page)
                VALUES (?, ?, ?)
            """, (comp_id, "NONE_FOUND", website))
            conn.commit()
            
        progress.record_done()
            
    conn.close()

if __name__ == '__main__':
    try:
        run_naukri_email_scraper()
    except Exception as e:
        import traceback
        traceback.print_exc()
        input("Press ENTER to close...")
