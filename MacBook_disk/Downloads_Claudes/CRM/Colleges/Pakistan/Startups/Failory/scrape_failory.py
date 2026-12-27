import sqlite3
import urllib.request
import ssl
import re
from bs4 import BeautifulSoup
import os

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/startups_pakistan.db"

def main():
    print("Starting Failory Pakistan Scraper...")
    ctx = ssl._create_unverified_context()
    url = 'https://www.failory.com/startups/pakistan'
    
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    
    try:
        with urllib.request.urlopen(req, context=ctx) as response:
            html = response.read().decode('utf-8')
    except Exception as e:
        print(f"Failed to fetch data: {e}")
        return

    soup = BeautifulSoup(html, 'html.parser')
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    count = 0

    for h in soup.find_all('h3'):
        text = h.get_text(strip=True)
        if re.match(r'^\d+\.', text):
            name = text.split('.', 1)[1].strip()
            
            try:
                cursor.execute("""
                    INSERT OR IGNORE INTO startups (name, website, email, industry, description, portal_source, email_sent)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, "", "", "", "", "Failory", 0))
                if cursor.rowcount > 0:
                    count += 1
                    print(f"Saved: {name}")
            except Exception as e:
                print(f"Error saving {name}: {e}")

    conn.commit()
    conn.close()
    print(f"Done! Saved {count} new startups to Pakistan DB.")

if __name__ == '__main__':
    main()
