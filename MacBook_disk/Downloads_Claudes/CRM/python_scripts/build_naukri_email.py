import os
import json
import sys

py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/scrape_emails.py'
with open(py_path, 'r') as f:
    content = f.read()

header = content[:content.find('def is_valid_company_url')]
header = header.replace('import ctypes', 'import ctypes\nfrom ddgs import DDGS\nimport time')

body = content[content.find('def is_valid_company_url'):content.find('def run_email_scraper():')]

main_func = '''
def get_website_from_ddg(company_name):
    query = f"{company_name} official website India"
    try:
        results = DDGS().text(query, max_results=3)
        for res in results:
            url = res.get('href', '')
            lower_url = url.lower()
            invalid = ['wikipedia', 'linkedin', 'naukri', 'glassdoor', 'justdial', 'zaubacorp', 'ambitionbox', 'indiamart', 'facebook', 'instagram', 'twitter']
            if any(x in lower_url for x in invalid):
                continue
            return url
    except Exception as e:
        print(f"DDG Error for {company_name}: {e}")
    return ""

def run_naukri_email_scraper():
    config_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json"
    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)
        
    db_path = config.get("search_db", "")
    if not db_path:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: Missing search_db in config.")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # RESOLVE WEBSITES FIRST
    cursor.execute("SELECT id, name FROM companies WHERE website = '' OR website IS NULL")
    no_web = cursor.fetchall()
    if no_web:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {len(no_web)} companies missing a website. Resolving via DuckDuckGo...")
        for idx, (comp_id, name) in enumerate(no_web, 1):
            print(f"[{idx}/{len(no_web)}] Resolving {name}...")
            website = get_website_from_ddg(name)
            if website:
                print(f"  -> {website}")
                cursor.execute("UPDATE companies SET website = ? WHERE id = ?", (website, comp_id))
            else:
                print(f"  -> Not found.")
                cursor.execute("UPDATE companies SET website = 'NONE_FOUND' WHERE id = ?", (comp_id,))
            conn.commit()
            time.sleep(1.5)
    
    # NOW SCRAPE EMAILS
    cursor.execute("""
        SELECT id, name, website FROM companies c
        WHERE website != '' AND website != 'NONE_FOUND' AND website IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM emails e WHERE e.company_id = c.id)
    """)
    companies = cursor.fetchall()
    total = len(companies)
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {total} companies to scan for emails.")
    
    for idx, (comp_id, name, website) in enumerate(companies, 1):
        if not is_valid_company_url(website):
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total}] Skipping synthetic/invalid domain: {name} ({website})")
            cursor.execute("""
                INSERT INTO emails (company_id, email, source_page)
                VALUES (?, ?, ?)
            """, (comp_id, "NONE_FOUND", website))
            conn.commit()
            continue

        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total}] Scanning {name} ({website})...")
        
        if not website.startswith('http'):
            website = 'http://' + website
            
        emails = crawl_company_for_emails(comp_id, website)
        
        if emails:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   Found emails: {', '.join(emails)}")
            for email in emails:
                cursor.execute("SELECT 1 FROM emails WHERE company_id = ? AND email = ?", (comp_id, email))
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO emails (company_id, email, source_page)
                        VALUES (?, ?, ?)
                    """, (comp_id, email, website))
            conn.commit()
        else:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]   No emails found for {name}.")
            cursor.execute("""
                INSERT INTO emails (company_id, email, source_page)
                VALUES (?, ?, ?)
            """, (comp_id, "NONE_FOUND", website))
            conn.commit()
            
        if idx % 25 == 0:
            winsound.Beep(1000, 500)
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] --- Processed {idx} records in {os.path.basename(__file__)} --- ")
            
        if idx % 100 == 0:
            os.system('cls' if os.name == 'nt' else 'clear')
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Found {total} companies to scan for emails. Continuing from {idx}...")
            
    conn.close()

if __name__ == '__main__':
    try:
        run_naukri_email_scraper()
    except Exception as e:
        import traceback
        traceback.print_exc()
        input("Press ENTER to close...")
'''

print(
    "build_naukri_email.py is obsolete — naukri_email_scraper.py already uses "
    "console_progress.py (beep/20 records, clear/20 lines, speak pending%/500 lines). "
    "Not overwriting the live scraper."
)
# Intentionally do not rewrite naukri_email_scraper.py
