import sqlite3
import json
import urllib.request
import ssl
from bs4 import BeautifulSoup
import os

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/nepal/colleges_nepal.db"

def main():
    print("Starting Nepal Wikipedia Scraper...")
    ctx = ssl._create_unverified_context()
    url = 'https://en.wikipedia.org/w/api.php?action=parse&page=List_of_universities_in_Nepal&format=json'
    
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
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    count = 0

    # Federal Universities table
    for row in tables[0].find_all('tr')[1:]:
        cols = row.find_all(['th', 'td'])
        if len(cols) >= 6:
            name_idx = 1
            city_idx = 5
            web_idx = -1
            
            # The column structure might vary slightly, but generally 1 is Name, 5 is Location, Last is Website
            name_th = cols[name_idx]
            name = name_th.get_text(strip=True).split('[')[0]
            city = cols[city_idx].get_text(strip=True)
            
            website_col = cols[web_idx]
            website = ''
            a_tag = website_col.find('a', class_='external text')
            if a_tag and 'href' in a_tag.attrs:
                website = a_tag['href']
            
            if name and name != "University[1]":
                cursor.execute("""
                    INSERT INTO colleges (name, city, website, email, university_affiliation, institution_type, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, city, website, "", "Nepal UGC", "Federal University", "Wikipedia_Nepal"))
                count += 1
                print(f"Saved: {name.encode('ascii', 'ignore').decode()} ({city.encode('ascii', 'ignore').decode()}) -> {website}")

    # Federal Autonomous Medical Institutes table
    if len(tables) > 1:
        for row in tables[1].find_all('tr')[1:]:
            cols = row.find_all(['th', 'td'])
            if len(cols) >= 6:
                name_idx = 1
                city_idx = 4
                web_idx = -1
                
                name_th = cols[name_idx]
                name = name_th.get_text(strip=True).split('[')[0]
                city = cols[city_idx].get_text(strip=True)
                
                website_col = cols[web_idx]
                website = ''
                a_tag = website_col.find('a', class_='external text')
                if a_tag and 'href' in a_tag.attrs:
                    website = a_tag['href']
                
                if name and name != "Institute[1]":
                    cursor.execute("""
                        INSERT INTO colleges (name, city, website, email, university_affiliation, institution_type, source)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (name, city, website, "", "Nepal Medical Council", "Medical Institute", "Wikipedia_Nepal"))
                    count += 1
                    print(f"Saved: {name.encode('ascii', 'ignore').decode()} ({city.encode('ascii', 'ignore').decode()}) -> {website}")

    conn.commit()
    conn.close()
    print(f"Done! Saved {count} universities to Nepal DB.")

if __name__ == '__main__':
    main()
