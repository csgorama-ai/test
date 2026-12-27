import sqlite3
import time
import random
import logging
from ddgs import DDGS
import urllib.parse
import urllib.request
import ssl
import re
import os
import argparse

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/startups_bangladesh.db"
EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'

BLACKLIST_DOMAINS = [
    'wikipedia.org',
    'facebook.com',
    'linkedin.com',
    'youtube.com',
    'twitter.com',
    'instagram.com',
    'crunchbase.com',
    'tracxn.com',
    'startuptalky.com',
    'failory.com'
]

def is_valid_website(url, name):
    try:
        domain = urllib.parse.urlparse(url).netloc.lower()
        for bad_domain in BLACKLIST_DOMAINS:
            if bad_domain in domain:
                return False
        return True
    except Exception:
        return False

def get_website(name):
    query = f"{name} Bangladesh official website startup"
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=3))
            for r in results:
                url = r.get('href')
                if url and is_valid_website(url, name):
                    return url
        return ""
    except Exception as e:
        if 'Ratelimit' in str(e) or '429' in str(e):
            time.sleep(60)
            return "RATE_LIMIT"
    return ""

def get_email(website):
    if not website.startswith('http'):
        website = 'https://' + website
        
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(website, headers={'User-Agent': 'Mozilla/5.0'})
    
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            html = response.read().decode('utf-8', errors='ignore')
            emails = re.findall(EMAIL_REGEX, html)
            
            valid_emails = []
            bad = ['example', 'yourname', '@2x', '@3x', '.png', '.jpg', 'sentry']
            for e in emails:
                e_lower = e.lower()
                if any(b in e_lower for b in bad): continue
                valid_emails.append(e_lower)
                
            if valid_emails:
                return max(set(valid_emails), key=valid_emails.count)
    except Exception:
        pass
    return ""

def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name, website, email FROM startups")
    startups = cursor.fetchall()
    
    for row in startups:
        sid = row['id']
        name = row['name']
        website = row['website']
        email = row['email']
        
        logger.info(f"Processing: {name}")
        
        # 1. Fetch Website if missing
        if not website:
            website = get_website(name)
            if website == "RATE_LIMIT":
                website = get_website(name)
            
            if website and website != "RATE_LIMIT":
                logger.info(f" -> Found Website: {website}")
                cursor.execute("UPDATE startups SET website = ? WHERE id = ?", (website, sid))
                conn.commit()
            else:
                logger.info(" -> No website found.")
                continue
                
        # 2. Fetch Email if missing
        if website and not email:
            email = get_email(website)
            if email:
                logger.info(f" -> Found Email: {email}")
                cursor.execute("UPDATE startups SET email = ? WHERE id = ?", (email, sid))
                conn.commit()
            else:
                logger.info(" -> No email found.")
                
        time.sleep(2)
        
    conn.close()
    logger.info("Done enriching Bangladesh startups.")

if __name__ == '__main__':
    main()
