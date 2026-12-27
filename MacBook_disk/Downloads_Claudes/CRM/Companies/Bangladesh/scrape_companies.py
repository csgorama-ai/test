import os
import sqlite3
import requests
from bs4 import BeautifulSoup
import argparse
from urllib.parse import urlparse

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db"

def scrape_directory(url, category):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    print(f"Scraping {url} for category: {category}")
    
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Heuristic: find all external links that might be company websites
        base_domain = urlparse(url).netloc
        companies_found = []
        
        for a in soup.find_all('a', href=True):
            href = a['href']
            text = a.get_text(strip=True)
            
            # Simple heuristic for external website
            if href.startswith('http') and base_domain not in href:
                # Exclude common non-company domains
                exclude = ['facebook.com', 'twitter.com', 'linkedin.com', 'google.com', 
                           'youtube.com', 'instagram.com', 'wikipedia.org', 'play.google.com']
                if not any(ex in href.lower() for ex in exclude) and len(text) > 2:
                    companies_found.append({
                        'name': text,
                        'website': href,
                        'category': category
                    })
                    
        # Connect to DB and insert
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        count = 0
        for comp in companies_found:
            # Check if exists
            cursor.execute("SELECT 1 FROM companies WHERE website = ?", (comp['website'],))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, ?, ?, ?)
                """, (comp['name'][:150], comp['category'], comp['website'], url))
                count += 1
                
        conn.commit()
        conn.close()
        
        print(f"Found {len(companies_found)} potential companies.")
        print(f"Inserted {count} new records into the database.")
        
    except Exception as e:
        print(f"Error scraping {url}: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape companies from a directory URL based on external links")
    parser.add_argument("url", help="The directory URL to scrape")
    parser.add_argument("--category", default="General", help="Category of the companies")
    args = parser.parse_args()
    
    scrape_directory(args.url, args.category)
