import sqlite3
import requests
import re
from datetime import datetime
from urllib.parse import urlparse

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db"
URL = "https://raw.githubusercontent.com/hamza121star/tech-companies-in-pakistan/master/README.md"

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
        
        # The markdown file has links in the format [Company Name](URL)
        links = re.findall(r'\[([^\]]+)\]\((http[^\)]+)\)', text)
        
        # Filter out links that are just documentation/socials, not companies
        excluded_domains = {'linkedin.com', 'facebook.com', 'github.com', 'twitter.com', 'youtube.com', 'google.com', 'instagram.com'}
        excluded_names = {'PR', '@mahmooyo', 'Cracking the coding Interview', 'Leetcode', 'Solving Product Design Interviews', 'The Design of Everyday Things', "Don't Make Me Think"}
        
        companies = []
        unique_domains = set()
        
        for name, url in links:
            name = name.strip()
            domain = extract_domain(url)
            
            if domain and domain not in excluded_domains and name not in excluded_names:
                if domain not in unique_domains:
                    # Clean up URL (some links go to /careers, we just want the base)
                    base_url = f"https://{domain}"
                    companies.append((name, 'IT / Tech', base_url))
                    unique_domains.add(domain)
                    
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Extracted {len(companies)} tech companies.")
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        count = 0
        for name, category, web in companies:
            cursor.execute("SELECT 1 FROM companies WHERE website LIKE ?", (f"%{extract_domain(web)}%",))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, ?, ?, 'GitHub hamza121star')
                """, (name, category, web))
                count += 1
                
        conn.commit()
        conn.close()
        
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {count} new companies into Pakistan database.")
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] You can now run your Email Scraper to find their contact info.")
        
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error: {e}")

if __name__ == "__main__":
    main()
