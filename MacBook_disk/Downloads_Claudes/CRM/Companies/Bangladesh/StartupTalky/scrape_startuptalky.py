import sqlite3
import urllib.request
import ssl
from bs4 import BeautifulSoup
import os
import sys

# Setup DB path relative to script
DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/startups_bangladesh.db"

def main():
    print("Starting StartupTalky Bangladesh Scraper...")
    ctx = ssl._create_unverified_context()
    url = 'https://startuptalky.com/top-bangladesh-startups/'
    
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    
    try:
        with urllib.request.urlopen(req, context=ctx) as response:
            html = response.read().decode('utf-8')
    except Exception as e:
        print(f"Failed to fetch data: {e}")
        return

    soup = BeautifulSoup(html, 'html.parser')
    
    # StartupTalky lists companies in h2 tags
    headings = soup.find_all('h2')
    if not headings:
        print("No companies found.")
        return
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    count = 0

    for h in headings:
        name = h.get_text(strip=True)
        # Filter out common non-company headings like "Conclusion", "FAQs"
        if name.lower() in ['conclusion', 'faqs', 'frequently asked questions', 'more startups']:
            continue
            
        if len(name) > 3:
            # Insert to db (ignore duplicates using OR IGNORE)
            try:
                cursor.execute("""
                    INSERT OR IGNORE INTO startups (name, website, email, industry, description, portal_source, email_sent)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, "", "", "", "", "StartupTalky", 0))
                if cursor.rowcount > 0:
                    count += 1
                    print(f"Saved: {name}")
            except Exception as e:
                print(f"Error saving {name}: {e}")

    conn.commit()
    conn.close()
    print(f"Done! Saved {count} new startups to Bangladesh DB.")

if __name__ == '__main__':
    main()
