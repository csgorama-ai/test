import sqlite3
import requests
import re
from datetime import datetime
from urllib.parse import urlparse

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db"
URL = "https://raw.githubusercontent.com/MBSTUPC/tech-companies-in-bangladesh/master/README.adoc"

def extract_domain(url):
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain.lower()
    except:
        return ""

def main():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Downloading tech companies database from GitHub...")
    try:
        response = requests.get(URL, timeout=15)
        response.raise_for_status()
        text = response.text
        
        companies = []
        # The .adoc file has lines like:
        # | https://www.netizenbd.com/[Website] | https://www.linkedin.com/company/netizen-it-limited/[LinkedIn] | https://www.facebook.com/netizenitltd/[Facebook] |
        # But earlier ones might just have direct links.
        # Let's extract anything that looks like a company link, excluding common platforms
        
        links = re.findall(r'(https?://[^\s\]\[]+)', text)
        
        excluded_domains = {'linkedin.com', 'facebook.com', 'github.com', 'twitter.com', 'youtube.com', 'google.com', 'instagram.com'}
        
        for link in links:
            # Clean up trailing chars from adoc format if regex didn't catch them
            if link.endswith('['): link = link[:-1]
            
            domain = extract_domain(link)
            if domain and domain not in excluded_domains:
                # Use domain as a proxy for company name if not easily parsable
                name = domain.split('.')[0].title()
                companies.append((name, 'IT / Tech', link))
                
        # Remove duplicates based on domain
        unique_companies = {}
        for n, c, w in companies:
            domain = extract_domain(w)
            if domain not in unique_companies:
                unique_companies[domain] = (n, c, w)
                
        final_list = list(unique_companies.values())
                    
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Extracted {len(final_list)} tech companies.")
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        count = 0
        for name, category, web in final_list:
            cursor.execute("SELECT 1 FROM companies WHERE website LIKE ?", (f"%{extract_domain(web)}%",))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, ?, ?, 'GitHub MBSTUPC')
                """, (name, category, web))
                count += 1
                
        conn.commit()
        conn.close()
        
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {count} new companies into Bangladesh database.")
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] You can now run your Email Scraper to find their contact info.")
        
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error: {e}")

if __name__ == "__main__":
    main()
