import sqlite3
import time
import random
import logging
from ddgs import DDGS
import urllib.parse
import os
import argparse

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/sri_lanka/colleges_srilanka.db"

BLACKLIST_DOMAINS = [
    'wikipedia.org',
    'facebook.com',
    'linkedin.com',
    'youtube.com',
    'twitter.com',
    'instagram.com',
    'ugc.ac.lk'
]

def is_valid_website(url, college_name):
    try:
        domain = urllib.parse.urlparse(url).netloc.lower()
        for bad_domain in BLACKLIST_DOMAINS:
            if bad_domain in domain:
                return False
        return True
    except Exception:
        return False

def get_website_for_college(college_name, city):
    query = f"{college_name} {city} Sri Lanka official website"
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=3))
            for r in results:
                url = r.get('href')
                if url and is_valid_website(url, college_name):
                    return url
        return ""
    except Exception as e:
        if 'Ratelimit' in str(e) or '429' in str(e):
            logger.warning("Rate limit hit! Sleeping for a while...")
            time.sleep(60)
            return "RATE_LIMIT"
        logger.error(f"Search failed for {college_name}: {e}")
    return ""

def main():
    parser = argparse.ArgumentParser(description="Enrich Sri Lanka database with official websites via DuckDuckGo")
    parser.add_argument("--limit", type=int, default=50, help="Number of colleges to process per run")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name, city FROM colleges WHERE website = '' OR website IS NULL LIMIT ?", (args.limit,))
    colleges = cursor.fetchall()
    
    logger.info(f"Found {len(colleges)} colleges missing websites to process.")
    
    updated_count = 0
    for row in colleges:
        college_id = row['id']
        name = row['name']
        city = row['city']
        
        logger.info(f"Searching for: {name} ({city})")
        
        url = get_website_for_college(name, city)
        
        if url == "RATE_LIMIT":
            url = get_website_for_college(name, city)
            
        if url and url != "RATE_LIMIT":
            logger.info(f" -> Found: {url}")
            cursor.execute("UPDATE colleges SET website = ? WHERE id = ?", (url, college_id))
            conn.commit()
            updated_count += 1
        else:
            logger.info(" -> No valid website found.")
            
        sleep_time = random.uniform(2, 4)
        time.sleep(sleep_time)

    logger.info(f"Done! Updated {updated_count} websites out of {len(colleges)} processed.")
    conn.close()

if __name__ == '__main__':
    main()
