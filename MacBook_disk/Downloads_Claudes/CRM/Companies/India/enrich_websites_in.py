import sqlite3
import requests
import re
from datetime import datetime
from urllib.parse import urlparse

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/companies_india.db"
URL = "https://raw.githubusercontent.com/ankushdutt/intern-india-tech/master/README.md"
NASSCOM_DB = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db"

# Curated list of giant Indian tech companies
CURATED = [
    ("TCS", "IT", "https://www.tcs.com"),
    ("Infosys", "IT", "https://www.infosys.com"),
    ("Wipro", "IT", "https://www.wipro.com"),
    ("HCL Technologies", "IT", "https://www.hcltech.com"),
    ("Tech Mahindra", "IT", "https://www.techmahindra.com"),
    ("LTI Mindtree", "IT", "https://www.ltimindtree.com"),
    ("Mphasis", "IT", "https://www.mphasis.com"),
    ("Hexaware", "IT", "https://www.hexaware.com"),
    ("Zomato", "Startups", "https://www.zomato.com"),
    ("Swiggy", "Startups", "https://www.swiggy.com"),
    ("Flipkart", "Startups", "https://www.flipkart.com"),
    ("Paytm", "Startups", "https://paytm.com"),
    ("Razorpay", "Startups", "https://razorpay.com"),
    ("CRED", "Startups", "https://cred.club"),
    ("Zerodha", "Startups", "https://zerodha.com"),
    ("Ola", "Startups", "https://www.olacabs.com"),
    ("Oyo", "Startups", "https://www.oyorooms.com"),
    ("Postman", "Startups", "https://www.postman.com"),
    ("Zoho", "IT", "https://www.zoho.com"),
    ("Freshworks", "IT", "https://www.freshworks.com")
]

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
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Downloading tech companies database for India...")
    companies = []
    unique_domains = set()
    
    # 1. Add curated
    for name, category, url in CURATED:
        domain = extract_domain(url)
        if domain not in unique_domains:
            companies.append((name, category, url))
            unique_domains.add(domain)

    # 2. Add from GitHub
    try:
        response = requests.get(URL, timeout=15)
        response.raise_for_status()
        text = response.text
        
        links = re.findall(r'\[([^\]]+)\]\((http[^\)]+)\)', text)
        excluded_domains = {'linkedin.com', 'facebook.com', 'github.com', 'twitter.com', 'youtube.com', 'google.com', 'instagram.com'}
        excluded_names = {'pittcsc list', 'pull request', 'filling out this form', 'here', 'link'}
        
        for name, url in links:
            name = name.strip()
            domain = extract_domain(url)
            
            if domain and domain not in excluded_domains and name.lower() not in excluded_names:
                if domain not in unique_domains:
                    base_url = f"https://{domain}"
                    companies.append((name, 'IT / Tech', base_url))
                    unique_domains.add(domain)
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error fetching GitHub: {e}")

    # 3. Pull top 300 verified companies from Nasscom DB to ensure a massive list
    try:
        nass_conn = sqlite3.connect(NASSCOM_DB)
        nass_cursor = nass_conn.cursor()
        # Fetching 300 to match the volume of Bangladesh (261)
        nass_cursor.execute("SELECT name, link FROM companies WHERE link IS NOT NULL AND link != '' LIMIT 300")
        for name, link in nass_cursor.fetchall():
            domain = extract_domain(link)
            if domain and domain not in unique_domains:
                companies.append((name, 'IT / Tech', link))
                unique_domains.add(domain)
        nass_conn.close()
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error fetching from Nasscom DB: {e}")

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Extracted {len(companies)} tech companies.")
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        count = 0
        for name, category, web in companies:
            cursor.execute("SELECT 1 FROM companies WHERE website LIKE ?", (f"%{extract_domain(web)}%",))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, ?, ?, 'Enrichment')
                """, (name, category, web))
                count += 1
                
        conn.commit()
        conn.close()
        
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {count} new companies into India database.")
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] You can now run your Email Scraper to find their contact info.")
        
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error writing to DB: {e}")

if __name__ == "__main__":
    main()
