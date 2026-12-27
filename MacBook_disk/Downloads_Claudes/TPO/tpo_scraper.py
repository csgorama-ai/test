#!/usr/bin/env python3
# tpo_scraper.py

import os
import sys
import re
import time
import random
import argparse
import sqlite3
import logging
import json
import smtplib
import subprocess
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from webdriver_manager.firefox import GeckoDriverManager

# ==================== CONSTANTS & SETUP ====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "tpo_scraper.log")
DB_FILE = os.path.join(BASE_DIR, "tpo_results.db")
KEYWORDS_FILE = os.path.join(BASE_DIR, "keywords.txt")
MARIONETTE_PORT = 2828  # Default Marionette port

# Set up logging to both file and stdout
logger = logging.getLogger("TPO_Scraper")
logger.setLevel(logging.INFO)

# File handler
fh = logging.FileHandler(LOG_FILE, encoding='utf-8')
fh.setLevel(logging.INFO)
fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(fh)

# Console handler
ch = logging.StreamHandler(sys.stdout)
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
logger.addHandler(ch)

IGNORE_TERMS = [
    "quora", "naukri", "linkedin", "youtube", "facebook", "reddit",
    "instagram", "indeed", "careers360", "naukrigulf", "freejobalert",
    "jooble", "gov.in", "simplyhired", "bank", "job", "internshala", "gov", "com"
]

# ==================== KEYWORD MANAGEMENT ====================
def load_keywords_from_file():
    """Loads search keywords from keywords.txt, or creates it with defaults if not present."""
    default_keywords = [
        "training and placement officer",
        "placement cell coordinator",
        "placement coordinator",
        "training and placement coordinator",
        "placement officer",
        "placement cell head"
    ]
    if not os.path.exists(KEYWORDS_FILE):
        try:
            with open(KEYWORDS_FILE, "w", encoding="utf-8") as f:
                f.write("\n".join(default_keywords) + "\n")
            logger.info(f"📝 Created default keywords file at: {KEYWORDS_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Could not write default keywords file: {e}")
            return default_keywords
            
    try:
        with open(KEYWORDS_FILE, "r", encoding="utf-8") as f:
            keywords = [line.strip() for line in f if line.strip()]
        if keywords:
            return [kw for kw in keywords if kw]
    except Exception as e:
        logger.error(f"❌ Error reading keywords file: {e}")
        
    return default_keywords

# Mapping of email/URL domains to clean, recognized college names
DOMAIN_MAP = {
    "coeptech": "COEP Technological University",
    "vssut": "Veer Surendra Sai University of Technology",
    "mnnit": "MNNIT Allahabad",
    "iitb": "IIT Bombay",
    "iitd": "IIT Delhi",
    "hbtu": "HBTU Kanpur",
    "iitbhilai": "IIT Bhilai",
    "nitj": "NIT Jalandhar",
    "ldce": "L.D. College of Engineering",
    "iith": "IIT Hyderabad",
    "icai": "ICAI",
    "iitk": "IIT Kanpur",
    "lpu": "Lovely Professional University",
    "msrit": "Ramaiah Institute of Technology",
    "iitm": "IIT Madras",
    "icmai": "ICMAI",
    "sandipfoundation": "Sandip Foundation",
    "dypimca": "DY Patil IMCA",
    "dypcaac": "DY Patil CAAC",
    "dypiu": "DY Patil International University",
    "rathinam": "Rathinam Group of Institutions",
    "ssvpsengg": "SSVPS's College of Engineering",
    "mgmu": "MGM University",
    "pescoe": "PES College of Engineering",
    "imr": "IMR",
    "coeosmanabad": "COE Osmanabad",
    "outr": "OUTR Bhubaneswar",
    "amu": "Aligarh Muslim University",
    "jadavpuruniversity": "Jadavpur University",
    "djsce": "Dwarkadas J. Sanghvi College of Engineering",
    "rvrjc": "RVR & JC College of Engineering",
    "mespune": "MES Pune",
    "somaiya": "K. J. Somaiya College of Engineering",
    "kjsce": "K. J. Somaiya College of Engineering",
    "davuniversity": "DAV University",
    "vgecg": "Vishwakarma Government Engineering College",
    "ayjnishd": "Ali Yavar Jung National Institute of Speech and Hearing Disabilities",
    "diat": "Defence Institute of Advanced Technology",
    "mituniversity": "MIT University",
    "samarth": "Samarth Docs",
    "nmu": "Kavayitri Bahinabai Chaudhari North Maharashtra University",
    "paruluniversity": "Parul University",
    "sliet": "Sant Longowal Institute of Engineering and Technology",
    "dei": "Dayalbagh Educational Institute",
    "mnit": "MNIT Jaipur",
    "nsuniv": "Netaji Subhas University",
    "iitbhu": "IIT BHU Varanasi",
    "sunshinegrouprajkot": "Sunshine Group Rajkot"
}

def clean_college_name(text):
    if not text:
        return ""
    text_clean = text.strip()
    
    # Remove generic TPO keywords and descriptions
    tpo_keywords = [
        r'(?i)\b(?:training\s+and\s+placement|training\s+&\s+placement|t\s*&\s*p|t\s+and\s+p|tnp)\s+(?:cell|office|department|dept|activities|portal|policy|procedure|services|committee|coordinator|officer|activities|events?|coordinator|coordinators|head|chief|general|manager|officers|team|group|association|forum|club|society|chapter|hub)?\b',
        r'(?i)\b(?:placement\s+and\s+training|training\s+and\s+placements?)\b',
        r'(?i)\b(?:placement|placements)\s+(?:cell|office|department|dept|activities|portal|policy|procedure|services|committee|coordinator|officer|activities|events?|coordinator|coordinators|head|chief|general|manager|officers|team|group|association|forum|club|society|chapter|hub)?\b',
        r'(?i)\b(?:career\s+services|office\s+of\s+career\s+services|ocs)\b',
        r'(?i)\b(?:students?\'?\s+placement\s+office|spo)\b',
        r'(?i)\b(?:training\s+and\s+placement\s+officer)\b',
        r'(?i)\btpo\b',
        r'(?i)\b(?:central\s+corporate\s+relations)\b',
        r'(?i)\b(?:industry,\s+training\s+and\s+placement\s+\(itp\))\b',
        r'(?i)\b(?:standard\s+operating\s+procedure\s+for)\b',
        r'(?i)\b(?:brief\s+profile\s+of)\b'
    ]
    for pattern in tpo_keywords:
        text_clean = re.sub(pattern, '', text_clean)
        
    # Clean up delimiters like -, |, ,, :, (, ), etc.
    text_clean = re.sub(r'[\-|:,\(\)\/]', ' ', text_clean)
    
    # Remove leading/trailing filler words and delimiters (keeps middle "of" and "and")
    text_clean = re.sub(r'^\s*(?:and|of|the|to|a|an|at|in|on|with|by|from|for)\s+', '', text_clean, flags=re.IGNORECASE)
    text_clean = re.sub(r'\s+(?:and|of|the|to|a|an|at|in|on|with|by|from|for)\s*$', '', text_clean, flags=re.IGNORECASE)
    
    # Strip multiple spaces
    text_clean = ' '.join(text_clean.split())
    
    lower_val = text_clean.lower()
    generic_words = ["functions", "coordinator", "officer", "placement", "training", "cell", "roles"]
    if len(text_clean.strip()) < 3 or lower_val in generic_words:
        return ""
        
    return text_clean.strip()

def get_domain_acronym(email_field, url):
    generic_domains = ["gmail", "yahoo", "hotmail", "outlook", "rediffmail", "proton", "sentry", "wixpress", "your"]
    from urllib.parse import urlparse
    
    if email_field:
        first_email = [e.strip() for e in email_field.split(",") if e.strip()][0]
        domain = first_email.split("@")[-1] if "@" in first_email else ""
        domain_name = re.sub(r'\.(?:ac|edu|res|gov|org|co)\.in$', '', domain)
        domain_name = re.sub(r'\.(?:com|org|net|edu)$', '', domain_name)
        parts = domain_name.split('.')
        if parts:
            for part in parts:
                part_lower = part.lower()
                if part_lower in generic_domains:
                    continue
                if part_lower in DOMAIN_MAP:
                    return DOMAIN_MAP[part_lower]
            first_part = parts[0].lower()
            if first_part not in generic_domains:
                return parts[0].upper()
                
    if url:
        try:
            domain = urlparse(url).netloc
            domain = re.sub(r'^www\.', '', domain)
            domain_name = re.sub(r'\.(?:ac|edu|res|gov|org|co)\.in$', '', domain)
            domain_name = re.sub(r'\.(?:com|org|net|edu)$', '', domain_name)
            parts = domain_name.split('.')
            if parts:
                for part in parts:
                    part_lower = part.lower()
                    if part_lower in generic_domains:
                        continue
                    if part_lower in DOMAIN_MAP:
                        return DOMAIN_MAP[part_lower]
                first_part = parts[0].lower()
                if first_part not in generic_domains:
                    return parts[0].upper()
        except Exception:
            pass
            
    return ""

def extract_college_name(google_title, page_title, url, email_field=""):
    cleaned_google = clean_college_name(google_title)
    cleaned_page = clean_college_name(page_title) if page_title else ""
    
    inst_keywords = [
        "university", "college", "institute", "academy", "school", "iit", "nit", 
        "iiit", "engineering", "technology", "science", "polytechnic", "vidyapeeth",
        "campus", "center", "centre", "shikshan", "mahavidyalaya"
    ]
    
    def has_inst_keyword(text):
        t_low = text.lower()
        return any(kw in t_low for kw in inst_keywords)
        
    domain_match = get_domain_acronym(email_field, url)
    if domain_match and domain_match not in ["GMAIL", "SENTRY", "WIXPRESS", "YOUR"]:
        return domain_match
        
    if cleaned_page and has_inst_keyword(cleaned_page) and len(cleaned_page) > 4:
        return cleaned_page
        
    if cleaned_google and has_inst_keyword(cleaned_google):
        return cleaned_google
        
    candidates = [c for c in [cleaned_page, cleaned_google] if c and len(c) > 3]
    if candidates:
        return max(candidates, key=len)
        
    if domain_match:
        return domain_match
        
    return google_title

# ==================== DB HELPER FUNCTIONS ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    # Create results table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE,
            name TEXT,
            email TEXT,
            phone TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Create keywords table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            term TEXT UNIQUE,
            last_page INTEGER DEFAULT 1,
            status TEXT DEFAULT 'pending'
        )
    """)
    conn.commit()
    return conn

def sync_keywords_to_db(conn):
    """Reads keywords from keywords.txt and inserts any new ones into the database."""
    file_keywords = load_keywords_from_file()
    cursor = conn.cursor()
    new_count = 0
    for term in file_keywords:
        try:
            cursor.execute("INSERT INTO keywords (term, last_page, status) VALUES (?, 1, 'pending')", (term,))
            new_count += 1
        except sqlite3.IntegrityError:
            # Already exists in DB
            pass
    if new_count > 0:
        conn.commit()
        logger.info(f"💾 Synced {new_count} new keywords from keywords.txt to database.")

def get_active_keyword(conn):
    """
    Retrieves the first keyword that is in_progress, 
    or the first pending keyword if none is in_progress.
    Returns (id, term, last_page, status) or (None, None, None, None).
    """
    cursor = conn.cursor()
    # First, look for an active keyword
    cursor.execute("SELECT id, term, last_page, status FROM keywords WHERE status = 'in_progress' ORDER BY id LIMIT 1")
    row = cursor.fetchone()
    if row:
        return row
    
    # Otherwise, pick the next pending one
    cursor.execute("SELECT id, term, last_page, status FROM keywords WHERE status = 'pending' ORDER BY id LIMIT 1")
    row = cursor.fetchone()
    if row:
        return row
        
    return None, None, None, None

def update_keyword_progress(conn, kw_id, last_page, status):
    cursor = conn.cursor()
    cursor.execute("UPDATE keywords SET last_page = ?, status = ? WHERE id = ?", (last_page, status, kw_id))
    conn.commit()

def is_url_processed(conn, url):
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM results WHERE url = ?", (url,))
    return cursor.fetchone() is not None

def save_record(conn, url, name, email, phone):
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT OR REPLACE INTO results (url, name, email, phone)
            VALUES (?, ?, ?, ?)
        """, (url, name, email, phone))
        conn.commit()
        return True
    except Exception as e:
        logger.error(f"❌ Error saving to database: {e}")
        return False

# ==================== REGEX EXTRACTION HELPER ====================
def extract_emails(html, text):
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b'
    found = set(re.findall(email_pattern, html) + re.findall(email_pattern, text))
    clean_emails = []
    for email in found:
        email_lower = email.lower()
        if any(email_lower.endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.pdf', '.css', '.js']):
            continue
        clean_emails.append(email)
    return clean_emails

def extract_phones(html, text):
    phone_pattern = r'(?:\+?\d{1,3}[\s\-\.]?)?\(?\d{2,5}\)?[\s\-\.]?\d{3,5}[\s\-\.]?\d{3,5}'
    tel_pattern = r'href="tel:([^"]+)"'
    tel_links = re.findall(tel_pattern, html)
    candidates = re.findall(phone_pattern, text)
    found = set(tel_links + candidates)
    
    clean_phones = []
    for phone in found:
        digits = re.sub(r'\D', '', phone)
        if 8 <= len(digits) <= 13:
            if len(set(digits)) > 2:
                clean_phones.append(phone.strip())
    return clean_phones

# ==================== BROWSER INTEGRATION ====================
def detect_marionette_port():
    """Checks if Marionette port is reachable using a standard socket connection."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", MARIONETTE_PORT))
        s.close()
        return True
    except Exception:
        return False

def get_firefox_driver():
    """Launches Firefox with Marionette or connects if already running."""
    logger.info("🔌 Setting up Firefox driver...")
    marionette_ready = detect_marionette_port()

    ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
    if not os.path.exists(ff_exe):
        ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"

    if not marionette_ready:
        if os.path.exists(ff_exe):
            logger.info("🚀 Launching Firefox with --marionette...")
            subprocess.Popen([ff_exe, "--marionette"])
            logger.info("⏳ Waiting 12 seconds for Firefox to load...")
            time.sleep(12)
        else:
            logger.warning(f"⚠️ Firefox binary not found at '{ff_exe}'. Scraping may fail if Firefox is not already running on port {MARIONETTE_PORT}.")

    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"⚠️ GeckoDriverManager().install() failed: {e}. Resolving from local cache...")
        wdm_path = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), ".wdm")
        import glob
        candidates = []
        if os.path.exists(wdm_path):
            candidates = sorted(
                glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe"), recursive=True),
                key=os.path.getmtime,
                reverse=True
            )
        gecko = candidates[0] if candidates else "geckodriver"

    options = Options()
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    
    service = Service(
        gecko,
        service_args=['--marionette-port', str(MARIONETTE_PORT), '--connect-existing']
    )
    
    try:
        driver = webdriver.Firefox(service=service, options=options)
        driver.set_page_load_timeout(35)
        logger.info("✅ Connected to Firefox successfully via Marionette!")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to attach/launch Firefox via Marionette: {e}")
        return None


def get_chrome_driver():
    """Launches Chrome with automation detection disabled."""
    logger.info("🔌 Setting up Chrome driver...")
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    
    options = webdriver.ChromeOptions()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("--window-size=1366,900")
    
    try:
        chrome_path = ChromeDriverManager().install()
        service = Service(chrome_path)
        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        })
        driver.set_page_load_timeout(35)
        logger.info("✅ Connected to Chrome successfully with automation detection disabled!")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to launch Chrome: {e}")
        return None

# ==================== EMAIL NOTIFICATION ====================
def send_summary_email(summary_text, log_path=None):
    email_config_path = r"/Users/sandeepjain/Downloads/Claudes/email1001.json"
    if not os.path.exists(email_config_path):
        logger.error(f"❌ Configuration file not found for summary email: {email_config_path}")
        return False
    try:
        with open(email_config_path, "r") as f:
            config = json.load(f)
        profiles = config.get("profiles", {})
        if not profiles:
            logger.error("❌ No profiles found in email1001.json")
            return False
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False

    recipient_email = "sandeepjain200019@gmail.com"
    subject = f"TPO Scraper Run Summary - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject

        # Attach text body
        msg.attach(MIMEText(summary_text, 'plain', 'utf-8'))

        # Attach log file
        if log_path and os.path.exists(log_path):
            filename = os.path.basename(log_path)
            try:
                with open(log_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=filename)
                part['Content-Disposition'] = f'attachment; filename="{filename}"'
                msg.attach(part)
                logger.info(f"📎 Attached log file to email: {filename}")
            except Exception as attachment_err:
                logger.warning(f"⚠️ Could not attach log file to email: {attachment_err}")

        logger.info(f"📨 Sending summary email from {sender_email} to {recipient_email}...")
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.quit()
        logger.info("✅ Email sent successfully!")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send email: {e}")
        return False

# ==================== MAIN SCRAPING WORKFLOW ====================
def should_ignore_url(url):
    url_lower = url.lower()
    for term in IGNORE_TERMS:
        if term in url_lower:
            return True, term
    return False, None

def main():
    parser = argparse.ArgumentParser(description="Scrape Google search for Training & Placement Officers and extract contacts.")
    parser.add_argument("-d", "--dry-run", action="store_true", help="Run without saving to DB or sending email.")
    parser.add_argument("-b", "--browser", choices=["chrome", "firefox"], default="chrome", help="Browser to use (chrome or firefox).")
    args = parser.parse_args()

    logger.info("============================================================")
    logger.info("   TPO Scraper Started")
    if args.dry_run:
        logger.info("   ⚠️ DRY RUN MODE ACTIVE - No DB writes or emails will occur.")
    logger.info("============================================================")

    # Initialize DB & Sync keywords from file
    conn = init_db()
    sync_keywords_to_db(conn)

    # Get active keyword from database
    kw_id, keyword, start_page, status = get_active_keyword(conn)
    if not keyword:
        logger.info("🎉 All keywords in the database have been marked as completed! Resetting statuses back to 'pending'.")
        cursor = conn.cursor()
        cursor.execute("UPDATE keywords SET status = 'pending', last_page = 1")
        conn.commit()
        kw_id, keyword, start_page, status = get_active_keyword(conn)

    if not keyword:
        logger.critical("❌ No keywords available to search. Exiting.")
        conn.close()
        sys.exit(1)

    logger.info(f"🎯 Active Search Keyword: '{keyword}' (ID: {kw_id})")
    logger.info(f"📚 Resuming from Page: {start_page} (Status: {status})")

    if args.browser == "chrome":
        driver = get_chrome_driver()
        if not driver:
            logger.warning("⚠️ Chrome launch failed. Falling back to Firefox...")
            driver = get_firefox_driver()
    else:
        driver = get_firefox_driver()

    if not driver:
        logger.critical("❌ Cannot proceed without a valid webdriver instance. Exiting.")
        conn.close()
        sys.exit(1)

    records_saved_this_run = 0
    total_processed_urls = 0
    current_page = start_page
    stop_execution = False

    max_records = 1 if args.dry_run else 20
    pause_interval = 1 if args.dry_run else 10

    try:
        while records_saved_this_run < max_records and not stop_execution:
            logger.info(f"🔎 Scraping Google Search page {current_page} (start={(current_page-1)*10}) for term: '{keyword}'...")
            google_url = f"https://www.google.com/search?q={keyword.replace(' ', '+')}&start={(current_page-1)*10}"
            
            try:
                driver.get(google_url)
            except Exception as e:
                logger.error(f"❌ Error loading Google Search page: {e}")
                break

            # Check for Google CAPTCHA
            if "google.com/sorry" in driver.current_url.lower() or "g-recaptcha" in driver.page_source.lower():
                logger.warning("⚠️ Google CAPTCHA detected! Please solve the CAPTCHA in the open Firefox window.")
                try:
                    import winsound
                    winsound.Beep(1000, 300)
                    winsound.Beep(1200, 300)
                except Exception:
                    pass
                
                try:
                    input("\n🛑 CAPTCHA detected! Please solve the CAPTCHA in the Firefox window, then press Enter here to resume...")
                except (IOError, EOFError):
                    logger.error("❌ Non-interactive environment. Cannot solve CAPTCHA. Stopping.")
                    break
                
                if "google.com/sorry" in driver.current_url.lower():
                    logger.error("❌ CAPTCHA was not solved. Stopping scraper.")
                    break

            # Sleep randomly to mimic human behavior
            time.sleep(random.uniform(4.0, 7.0))

            # Find all search result headers (h3 elements)
            try:
                h3_elements = driver.find_elements(By.TAG_NAME, "h3")
            except Exception as e:
                logger.error(f"❌ Error locating search results: {e}")
                break

            search_results = []
            for h3 in h3_elements:
                try:
                    parent = h3.find_element(By.XPATH, "./ancestor::a")
                    href = parent.get_attribute("href")
                    title = h3.text.strip()
                    if href and title:
                        search_results.append((href, title))
                except Exception:
                    continue

            logger.info(f"📄 Found {len(search_results)} search results on page {current_page}")

            if not search_results:
                logger.warning(f"⚠️ No search results found on page {current_page} for keyword: '{keyword}'.")
                
                # Mark this keyword as completed in the database
                update_keyword_progress(conn, kw_id, 1, 'completed')
                logger.info(f"🔄 Marked keyword '{keyword}' as completed in database. Next run will start the next pending keyword.")
                break

            for url, title in search_results:
                if records_saved_this_run >= max_records:
                    logger.info(f"🎯 Saved/Processed {max_records} records this run. Reached limit.")
                    stop_execution = True
                    break

                # 1. Ignore filter check
                ignored, matched_term = should_ignore_url(url)
                if ignored:
                    logger.info(f"⏭️ Skipping ignored URL: {url} (Matches ignore term: '{matched_term}')")
                    continue

                # 2. Check if already processed
                if is_url_processed(conn, url):
                    logger.info(f"⏭️ Skipping already processed URL: {url}")
                    continue

                total_processed_urls += 1
                logger.info(f"🌐 Opening target URL: {url} | Name/Title: {title}")

                # Open in a new tab to avoid breaking Google Search page state
                original_window = driver.current_window_handle
                driver.execute_script("window.open('');")
                driver.switch_to.window(driver.window_handles[-1])

                emails = []
                phones = []
                success = False

                page_title = ""
                try:
                    driver.get(url)
                    time.sleep(random.uniform(3.0, 6.0))
                    
                    try:
                        page_title = driver.title
                    except Exception:
                        pass
                        
                    html_source = driver.page_source
                    body_text = ""
                    try:
                        body_text = driver.find_element(By.TAG_NAME, "body").text
                    except Exception:
                        pass

                    emails = extract_emails(html_source, body_text)
                    phones = extract_phones(html_source, body_text)
                    success = True
                except Exception as e:
                    logger.error(f"❌ Failed to load target URL {url}: {e}")
                finally:
                    driver.close()
                    driver.switch_to.window(original_window)

                if success:
                    email_str = ", ".join(emails) if emails else ""
                    phone_str = ", ".join(phones) if phones else ""
                    
                    # Clean and extract correct college/institution name
                    college_name = extract_college_name(title, page_title, url, email_str)

                    logger.info(f"📊 Extracted College Name: '{college_name}' (Original title: '{title}', Page title: '{page_title}')")
                    logger.info(f"📊 Extracted Emails: {email_str or 'None'}")
                    logger.info(f"📊 Extracted Phones: {phone_str or 'None'}")

                    if not args.dry_run:
                        saved = save_record(conn, url, college_name, email_str, phone_str)
                        if saved:
                            records_saved_this_run += 1
                    else:
                        logger.info(f"ℹ️ [DRY RUN] Record '{college_name}' would be saved to DB.")
                        records_saved_this_run += 1

                    time.sleep(random.uniform(2.0, 5.0))

                    if records_saved_this_run > 0 and records_saved_this_run % pause_interval == 0:
                        logger.info(f"⏸️ Saved/Processed {records_saved_this_run} records so far in this run.")
                        try:
                            user_input = input("\n📝 Continue scraping? Press Enter/C to continue, Q to quit: ").strip().lower()
                            if user_input == 'q':
                                logger.info("🛑 User requested to quit. Exiting scraper loop...")
                                stop_execution = True
                                break
                        except (IOError, EOFError):
                            logger.warning("⚠️ Non-interactive environment detected. Continuing automatically...")

            # Move to next search page and save progress
            if not stop_execution:
                current_page += 1
                update_keyword_progress(conn, kw_id, current_page, 'in_progress')
                logger.info(f"💾 Saved page progress: Page {current_page} (in_progress) for keyword ID {kw_id}.")

                time.sleep(random.uniform(30.0, 60.0))

    except KeyboardInterrupt:
        logger.warning("\n⚠️ Script interrupted by keyboard. Exiting gracefully...")
    finally:
        conn.close()

        try:
            driver.quit()
            logger.info("✓ Selenium webdriver session closed.")
        except Exception:
            pass

        # Compile execution summary
        summary = (
            f"TPO Google Scraper Run Summary\n"
            f"=============================\n"
            f"Run Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Dry Run Mode: {args.dry_run}\n"
            f"Active Keyword: '{keyword}' (ID: {kw_id})\n"
            f"Pages Processed: {current_page - start_page}\n"
            f"Total Target URLs Processed: {total_processed_urls}\n"
            f"Records Saved/Processed This Run: {records_saved_this_run}\n"
            f"Next Resume Page for this keyword: {current_page}\n"
            f"Log File Location: {LOG_FILE}\n"
            f"Database File: {DB_FILE}\n"
        )
        logger.info("\n" + summary)

        if not args.dry_run:
            send_summary_email(summary, LOG_FILE)

if __name__ == "__main__":
    main()
