import sqlite3
import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin
from datetime import datetime

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db"

# Regex for finding email addresses
EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')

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
            response = requests.get(url, headers=headers, timeout=10)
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

def run_email_scraper():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Find companies that have a website but no emails yet
    cursor.execute("""
        SELECT id, name, website FROM companies c
        WHERE website IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM emails e WHERE e.company_id = c.id)
    """)
    companies = cursor.fetchall()
    total = len(companies)
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {total} companies to scan for emails.")
    
    for idx, (comp_id, name, website) in enumerate(companies, 1):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total}] Scanning {name} ({website})...")
        
        # Quick check to ensure the URL has a scheme
        if not website.startswith('http'):
            website = 'http://' + website
            
        emails = crawl_company_for_emails(comp_id, website)
        
        if emails:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Found emails: {', '.join(emails)}")
            for email in emails:
                # Check if it already exists to avoid duplicates
                cursor.execute("SELECT 1 FROM emails WHERE company_id = ? AND email = ?", (comp_id, email))
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO emails (company_id, email, source_page)
                        VALUES (?, ?, ?)
                    """, (comp_id, email, website))
            conn.commit()
        else:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   No emails found for {name}.")
            
            # Mark that we've tried to avoid rescanning endlessly
            # We can insert a dummy 'None' email or just add a 'scanned' column.
            # To keep it simple, we insert a placeholder
            cursor.execute("""
                INSERT INTO emails (company_id, email, source_page)
                VALUES (?, ?, ?)
            """, (comp_id, "NONE_FOUND", website))
            conn.commit()
            
    conn.close()

if __name__ == "__main__":
    run_email_scraper()
