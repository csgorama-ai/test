import sqlite3
import requests
import concurrent.futures
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin
from datetime import datetime
import json
import sys
import os
import threading
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

# Regex for finding email addresses
EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,255}\.[a-zA-Z]{2,10}')

INVALID_URL_PATTERNS = [
    'pk-enterprise-', 'bd-corporation-', 'example.com', 'localhost',
    'test.com', 'domain.com', 'placeholder'
]

DEFAULT_WORKERS = 15


def start_prevent_sleep():
    """Keep Mac awake while scraping (no keyboard/mouse needed)."""
    import subprocess

    if sys.platform != "darwin":
        return None
    try:
        return subprocess.Popen(
            ["caffeinate", "-dims", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None


def stop_prevent_sleep(proc) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


def is_valid_company_url(url):
    if not url or not isinstance(url, str):
        return False
    url_lower = url.lower()
    return not any(pat in url_lower for pat in INVALID_URL_PATTERNS)

def extract_emails_from_text(text):
    return set(EMAIL_REGEX.findall(text))

def crawl_company_for_emails(company_id, start_url, out=None):
    _out = out if out is not None else print
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    emails_found = set()
    visited = set()
    to_visit = [start_url]
    
    # We will only visit up to 3 pages per site to avoid long crawls
    max_pages = 3
    pages_visited = 0
    
    while to_visit and pages_visited < max_pages:
        url = to_visit.pop(0)
        if url in visited:
            continue
            
        visited.add(url)
        pages_visited += 1
        _out(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Visiting {url}...")
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code != 200:
                continue
                
            soup = BeautifulSoup(response.text, 'html.parser')
            new_emails = set()
            if soup.body:
                text = soup.body.get_text(separator=' ')
                # De-obfuscate emails
                text = re.sub(r'\s*\[\s*at\s*\]\s*', '@', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\(\s*at\s*\)\s*', '@', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\[\s*dot\s*\]\s*', '.', text, flags=re.IGNORECASE)
                text = re.sub(r'\s*\(\s*dot\s*\)\s*', '.', text, flags=re.IGNORECASE)
                new_emails = extract_emails_from_text(text)
            
            # Filter out common false positives like image extensions
            for email in new_emails:
                crm_root = r'/Users/sandeepjain/Downloads/Claudes/CRM'
                if crm_root not in sys.path:
                    sys.path.append(crm_root)
                from email_intelligence import is_valid_real_email
                if is_valid_real_email(email):
                    emails_found.add(email.lower())
            
            # If we are on the first page, try to find a 'Contact' page
            if pages_visited == 1:
                link_soup = BeautifulSoup(response.text, 'html.parser')
                for a in link_soup.find_all('a', href=True):
                    href = a['href']
                    if 'contact' in href.lower() or 'about' in href.lower():
                        full_url = urljoin(start_url, href)
                        if full_url not in visited and full_url.startswith('http'):
                            to_visit.append(full_url)
                            
        except Exception as e:
            _out(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Error visiting {url}: {e}")
            
    return emails_found


def _save_emails(db_path, lock, comp_id, website, emails):
    with lock:
        conn = sqlite3.connect(db_path, timeout=60.0)
        cur = conn.cursor()
        if emails:
            for email in emails:
                cur.execute(
                    "SELECT 1 FROM emails WHERE company_id = ? AND email = ?",
                    (comp_id, email),
                )
                if not cur.fetchone():
                    cur.execute(
                        "INSERT INTO emails (company_id, email, source_page) VALUES (?, ?, ?)",
                        (comp_id, email, website),
                    )
        else:
            cur.execute(
                "INSERT INTO emails (company_id, email, source_page) VALUES (?, ?, ?)",
                (comp_id, "NONE_FOUND", website),
            )
        conn.commit()
        conn.close()


def _process_one(args):
    idx, total, comp_id, name, website, db_path, lock, progress = args
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _out(msg: str) -> None:
        if progress is not None:
            progress.print(msg)
        else:
            print(msg)

    if not is_valid_company_url(website):
        _out(f"[{ts}] [{idx}/{total}] Skipping synthetic/invalid domain: {name} ({website})")
        _save_emails(db_path, lock, comp_id, website, set())
        return ("skip", comp_id, set())

    if not website.startswith("http"):
        website = "http://" + website

    _out(f"[{ts}] [{idx}/{total}] Scanning {name} ({website})...")
    emails = crawl_company_for_emails(comp_id, website, out=_out)
    if emails:
        _out(
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Found emails: {', '.join(emails)}"
        )
    else:
        _out(
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   No emails found for {name}."
        )
    _save_emails(db_path, lock, comp_id, website, emails)
    return ("ok", comp_id, emails)


def run_email_scraper():
    from console_progress import ConsoleProgress, speak_pending_pct

    workers = DEFAULT_WORKERS
    config_path = "scraper_config.json"
    argv = list(sys.argv[1:])
    # Optional: scrape_emails.py [--workers N] [config.json]
    if "--workers" in argv:
        i = argv.index("--workers")
        workers = int(argv[i + 1])
        del argv[i : i + 2]
    if argv:
        config_path = argv[0]
        
    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)
        
    db_path = config.get("search_db", "")
    if not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing search_db in config.")
        return

    workers = max(1, int(config.get("max_workers", workers)))

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Find companies that have a website but no emails yet
    cursor.execute("""
        SELECT id, name, website FROM companies c
        WHERE website IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM emails e WHERE e.company_id = c.id)
    """)
    companies = cursor.fetchall()
    conn.close()
    total = len(companies)
    progress = ConsoleProgress(total, label="Company Email Scraper")
    progress.print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
        f"Found {total} companies to scan for emails | workers={workers}"
    )
    if total == 0:
        return

    try:
        import subprocess
        subprocess.Popen(
            ["say", f"Company Email Scraper starting, {total} companies"]
            if sys.platform == "darwin"
            else ["espeak", f"Company Email Scraper starting, {total} companies"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass

    lock = threading.Lock()
    jobs = [
        (idx, total, comp_id, name, website, db_path, lock, progress)
        for idx, (comp_id, name, website) in enumerate(companies, 1)
    ]

    done = 0
    caffeinate_proc = start_prevent_sleep()
    if caffeinate_proc is not None:
        progress.print(
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
            f"macOS sleep prevention active (caffeinate)"
        )
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(_process_one, jobs):
                progress.record_done()
                done += 1
    finally:
        stop_prevent_sleep(caffeinate_proc)

    progress.print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Done. Processed {done}/{total}."
    )
    speak_pending_pct("Company Email Scraper", done, total)

if __name__ == "__main__":
    try:
        run_email_scraper()
    except Exception as e:
        import traceback
        print("\n========================================================")
        traceback.print_exc()
        print("========================================================")
        input("\n[FATAL ERROR] The script crashed! Press Enter to close this window...")
