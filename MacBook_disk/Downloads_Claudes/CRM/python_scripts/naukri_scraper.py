import time
import winsound
import os
import json
import sqlite3
import os
import sys
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import datetime

CONFIG_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json"


def main():
    if not os.path.exists(CONFIG_PATH):
        print(f"Error: Config not found at {CONFIG_PATH}")
        sys.exit(1)

    with open(CONFIG_PATH, 'r') as f:
        config = json.load(f)

    db_path = config.get("search_db")

    print("Initializing Chrome Webdriver...")
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    
    driver = webdriver.Chrome(options=options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

    credentials = config.get("naukri_credentials", {})
    email = credentials.get("email", "")
    password = credentials.get("password", "")
    
    if email and password and email != "YOUR_EMAIL_HERE":
        print(f"Attempting to login automatically as {email}...")
        driver.get("https://www.naukri.com/nlogin/login")
        time.sleep(5)
        try:
            # Common IDs for Naukri login
            try:
                username_field = driver.find_element(By.ID, "usernameField")
                password_field = driver.find_element(By.ID, "passwordField")
            except:
                # Fallback to general input types
                username_field = driver.find_element(By.XPATH, "//input[@type='text']")
                password_field = driver.find_element(By.XPATH, "//input[@type='password']")
                
            username_field.clear()
            username_field.send_keys(email)
            
            password_field.clear()
            password_field.send_keys(password)
            password_field.send_keys(Keys.RETURN)
            
            print("Login credentials submitted. Waiting 10 seconds for navigation...")
            time.sleep(10)
        except Exception as e:
            print("Could not automatically login. Please login manually.")
            input("Press ENTER here *AFTER* you are ready... ")
    else:
        driver.get("https://www.naukri.com/mnjuser/recommendedjobs")
        print("\n==========================================================")
        print("ACTION REQUIRED: Please login or set up your session in the browser.")
        print("==========================================================")
        input("Press ENTER here *AFTER* you are ready... ")
    
    print("Session confirmed. Starting scraping process...")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Ensure tables exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            category TEXT,
            website TEXT,
            source_url TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER,
            email TEXT,
            source_page TEXT,
            FOREIGN KEY(company_id) REFERENCES companies(id)
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS search_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT UNIQUE,
            status TEXT DEFAULT 'pending'
        )
    ''')
    conn.commit()

    cursor.execute("SELECT COUNT(*) FROM search_queries")
    total_queries = cursor.fetchone()[0]

    cursor.execute("SELECT id, query FROM search_queries WHERE status = 'pending'")
    pending_queries = cursor.fetchall()
    
    if not pending_queries:
        print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ALL {total_queries} QUERIES HAVE BEEN COMPLETED! Add more to the database to continue.")
        conn.close()
        driver.quit()
        return

    total_added = 0
    from console_progress import ConsoleProgress
    progress = ConsoleProgress(len(pending_queries), label="Naukri Scraper")

    # Start loop
    for idx, (query_id, query) in enumerate(pending_queries, 1):
        actual_idx = total_queries - len(pending_queries) + idx
        progress.print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{actual_idx}/{total_queries}] Searching for: '{query}'")
        
        # Format the URL for Naukri search
        formatted_query = query.lower().replace(" ", "-")
        search_url = f"https://www.naukri.com/{formatted_query}-jobs"
        
        driver.get(search_url)
        time.sleep(5)  # Wait for page to load
        
        # Try multiple common class names for companies on Naukri
        company_elements = driver.find_elements(By.XPATH, "//a[contains(@class, 'comp-name') or contains(@class, 'companyInfo') or contains(@class, 'name')]")
        
        # Filter elements that actually look like company names (usually they have title attribute)
        valid_companies = []
        for elem in company_elements:
            try:
                text = elem.text.strip()
                title = elem.get_attribute("title")
                # Naukri company names usually match the title attribute
                if text and len(text) > 2 and (title and text in title):
                    valid_companies.append(text)
            except:
                pass
                
        # If the direct URL doesn't work well or didn't yield valid companies, we use the search bar
        if not valid_companies:
            print("Direct URL didn't yield results, trying the search bar...")
            driver.get("https://www.naukri.com/")
            time.sleep(3)
            try:
                # Find search box (Naukri often changes this, trying a few common classes)
                try:
                    search_box = driver.find_element(By.XPATH, "//input[contains(@placeholder, 'Skills') or contains(@class, 'suggestor-input')]")
                except:
                    # Fallback to any visible text input on the homepage
                    search_box = driver.find_element(By.XPATH, "//input[@type='text']")
                    
                search_box.clear()
                search_box.send_keys(query)
                search_box.send_keys(Keys.RETURN)
                time.sleep(5)
                
                company_elements = driver.find_elements(By.XPATH, "//a[contains(@class, 'comp-name') or contains(@class, 'companyInfo') or contains(@class, 'name')]")
                for elem in company_elements:
                    try:
                        text = elem.text.strip()
                        title = elem.get_attribute("title")
                        if text and len(text) > 2 and (title and text in title):
                            valid_companies.append(text)
                    except:
                        pass
            except Exception as e:
                print(f"Error using search bar: {e}")
        
        if not valid_companies:
            print(f"No companies found for query '{query}'. (The site structure might have changed)")
            continue
            
        companies_found = set(valid_companies)
        
        print(f"Found {len(companies_found)} companies on the first page.")
        
        new_added = 0
        for name in companies_found:
            # Check if it already exists
            cursor.execute("SELECT 1 FROM companies WHERE name = ?", (name,))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO companies (name, category, website, source_url)
                    VALUES (?, ?, ?, ?)
                """, (name, 'Naukri Scraper', '', search_url))
                total_added += 1
                new_added += 1
                
        # Mark query as completed
        cursor.execute("UPDATE search_queries SET status = 'completed' WHERE id = ?", (query_id,))
        conn.commit()
        
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Inserted {new_added} NEW unique companies into DB (Total accumulated: {total_added}). Moving to next query...")
        time.sleep(3)
        progress.record_done()
        
    conn.close()
    driver.quit()
    print(f"\n==========================================================")
    print(f"DONE! Successfully added a total of {total_added} new companies.")

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        input("Press ENTER to exit...")
