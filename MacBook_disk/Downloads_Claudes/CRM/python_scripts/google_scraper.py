import sqlite3
import json
import argparse
from urllib.parse import urlparse
from ddgs import DDGS
from googlesearch import search
from bs4 import BeautifulSoup
import requests
from datetime import datetime
import time
import random
import os
import sys
import winsound
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

# Initialize Text-to-Speech Engine


def extract_domain(url):
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain.lower()
    except:
        return ""

def is_valid_company_domain(domain):
    # Aggressive filter to exclude ANY site that looks like a directory, social media, news, or aggregator.
    # If it is one of these, it's NOT a real company we want to email.
    invalid = [
        'facebook.com', 'linkedin.com', 'twitter.com', 'instagram.com', 'youtube.com', 'pinterest.com',
        'glassdoor', 'ambitionbox', 'naukri', 'justdial', 'wikipedia.org', 'indiamart',
        'clutch.co', 'goodfirms.co', 'techbehemoths.com', 'yellowpages', 'yelp.com',
        'pakbiz.com', 'businessdirectory.pk', 'addressbazar.com', 'bangladeshbusinessdir.com',
        'bdtradeinfo.com', 'b2bmap.com', 'upcity.com', 'sortlist.com', 'crunchbase.com',
        'zoominfo.com', 'apollo.io', 'g2.com', 'capterra.com', 'trustpilot.com', 'foursquare',
        'rozee.pk', 'bdjobs.com', 'archive.org', 'bloomberg.com', 'reuters.com', 'nytimes.com', 
        'forbes.com', 'medium.com', 'google.com', 'apple.com', 'microsoft.com', 'amazon.com',
        'github.com', 'stackoverflow.com', 'whatsapp.com', 'telegram.org'
    ]
    
    for inv in invalid:
        if inv in domain:
            return False
    return True

def worth_deep_scraping(url):
    # Sites that are walled gardens, require JS, or don't have external links.
    # We skip visiting these entirely to save time.
    useless_portals = [
        'glassdoor', 'zoominfo.com', 'lusha.com', 'dnb.com', 'linkedin.com', 'facebook.com',
        'twitter.com', 'instagram.com', 'youtube.com', 'pinterest.com', 'scribd.com',
        'bloomberg.com', 'reuters.com', 'forbes.com', 'wsj.com', 'nytimes.com'
    ]
    url_lower = url.lower()
    for portal in useless_portals:
        if portal in url_lower:
            return False
    return True

def extract_deep_links(serp_url):
    """Visits the SERP URL (e.g. an article) and extracts all external hrefs."""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept-Encoding': 'gzip, deflate'
    }
    found_links = []
    try:
        r = requests.get(serp_url, headers=headers, timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, 'html.parser')
            for a in soup.find_all('a', href=True):
                href = a['href']
                if href.startswith('http'):
                    found_links.append(href)
    except Exception as e:
        print(f"      [!] Failed to deep-scrape {serp_url[:50]}... Error: {e}")
    return found_links

def main():
    if len(sys.argv) > 1:
        config_path = sys.argv[1]
    else:
        config_path = "scraper_config.json"
        
    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)

    # Support both the old single string or the new array of queries
    queries = config.get("search_queries", [])
    if not queries and config.get("search_query"):
        queries = [config.get("search_query")]
        
    db_path = config.get("search_db", "")
    num_results = config.get("search_num", 20)

    if not queries or not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing search_queries or search_db in config.")
        return
        
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Loaded {len(queries)} search queries from config.")
    
    # Initialize the database and ensure the state-tracking table exists
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS completed_queries (
            query TEXT UNIQUE
        )
    """)
    conn.commit()
    
    total_session_inserted = 0
    from console_progress import ConsoleProgress
    progress = ConsoleProgress(len(queries), label="Google Scraper")
    
    for query_index, query in enumerate(queries, 1):
        progress.print(f"\n========================================================")
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Query {query_index}/{len(queries)}: '{query}'")
        
        # Check if we already did this query
        cursor.execute("SELECT 1 FROM completed_queries WHERE query = ?", (query,))
        if cursor.fetchone():
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Skipping... (Already completed in a previous run)")
            progress.record_done()
            continue
            
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting Google Search for query: '{query}'")
        
        serp_urls = []
        google_failed = False
    
        try:
            for result in search(query, num_results=num_results, lang="en"):
                serp_urls.append(result)
                time.sleep(2.0)
        except Exception as e:
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Google Search Error: {e}")
            if "429" in str(e):
                progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] WARNING: Google blocked your IP (429). Initiating Smart Failover to DuckDuckGo...")
                google_failed = True
    
        if google_failed or not serp_urls:
            try:
                progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Querying DuckDuckGo...")
                with DDGS() as ddgs:
                    results = ddgs.text(query, max_results=num_results)
                    if results:
                        for r in results:
                            serp_urls.append(r.get('href', ''))
            except Exception as e:
                progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] DDG Error: {e}")
    
        # Filter out invalid or useless SERP links (like Glassdoor, Zoominfo, etc)
        serp_urls = [u for u in serp_urls if u and worth_deep_scraping(u)]
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {len(serp_urls)} directory/article links from Search Engine.")
        
        if not serp_urls:
            progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] No results for this query. Moving to next.")
            # Still mark as completed so we don't keep retrying a dead query
            try:
                cursor.execute("INSERT INTO completed_queries (query) VALUES (?)", (query,))
                conn.commit()
            except sqlite3.Error:
                pass
            progress.record_done()
            continue
            
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] STAGE 2: Deep Extraction Phase")
        
        all_deep_urls = set()
        for i, url in enumerate(serp_urls, 1):
            progress.print(f"  -> Deep Scraping ({i}/{len(serp_urls)}): {url[:70]}...")
            deep_links = extract_deep_links(url)
            all_deep_urls.update(deep_links)
            time.sleep(random.uniform(1.5, 3.0))  # Sleep to avoid rate limits on the target directories
            
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Extracted a total of {len(all_deep_urls)} raw links from inside those articles.")
        
        count = 0
        unique_domains = set()
        
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Filtering and inserting into database...")
        for url in all_deep_urls:
            domain = extract_domain(url)
            if domain and is_valid_company_domain(domain) and domain not in unique_domains:
                unique_domains.add(domain)
                cursor.execute("SELECT 1 FROM companies WHERE website LIKE ?", (f"%{domain}%",))
                if not cursor.fetchone():
                    name = domain.split('.')[0].title()
                    try:
                        cursor.execute("""
                            INSERT INTO companies (name, category, website, source_url)
                            VALUES (?, ?, ?, ?)
                        """, (name, 'Deep Scraper', url, f"Search: {query}"))
                        count += 1
                    except sqlite3.Error:
                        pass
                        
        # Mark this query as completed!
        try:
            cursor.execute("INSERT INTO completed_queries (query) VALUES (?)", (query,))
            conn.commit()
        except sqlite3.Error:
            pass
        
        progress.print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Success! Inserted {count} genuine companies into the database for this query.")
        total_session_inserted += count
        progress.record_done()
        
    conn.close()
    print(f"\n========================================================")
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ALL QUERIES COMPLETED!")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        print("\n========================================================")
        traceback.print_exc()
        print("========================================================")
        input("\n[FATAL ERROR] The script crashed! Press Enter to close this window...")
