import sqlite3
import json
import urllib.request
import urllib.error
import ssl
from bs4 import BeautifulSoup
import os

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/sri_lanka/colleges_srilanka.db"

def main():
    print("Starting Sri Lanka Wikipedia Scraper...")
    ctx = ssl._create_unverified_context()
    url = 'https://en.wikipedia.org/w/api.php?action=parse&page=List_of_universities_in_Sri_Lanka&format=json'
    
    print("Fetching Wikipedia data...")
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    
    try:
        with urllib.request.urlopen(req, context=ctx) as response:
            data = json.loads(response.read().decode('utf-8'))
            html = data['parse']['text']['*']
    except Exception as e:
        print(f"Failed to fetch data: {e}")
        return

    soup = BeautifulSoup(html, 'html.parser')
    tables = soup.find_all('table', class_='wikitable')
    
    if not tables:
        print("No tables found.")
        return
        
    main_table = tables[0]
    rows = main_table.find_all('tr')
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    count = 0
    # First two rows are usually headers
    for row in rows[2:]:
        cols = row.find_all(['td', 'th'])
        if len(cols) >= 3:
            name = cols[0].get_text(strip=True)
            # Remove citations like [1]
            name = name.split('[')[0].strip()
            city = cols[1].get_text(strip=True)
            
            # Filter out non-universities if any slip through
            if name and "University" in name or "Institute" in name:
                # Insert to db
                cursor.execute("""
                    INSERT INTO colleges (name, city, website, email, university_affiliation, institution_type, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, city, "", "", "UGC Sri Lanka", "Public University", "Wikipedia_Sri_Lanka"))
                count += 1
                print(f"Saved: {name} ({city})")
                
    conn.commit()
    conn.close()
    print(f"Done! Saved {count} universities to Sri Lanka DB.")

if __name__ == '__main__':
    main()
