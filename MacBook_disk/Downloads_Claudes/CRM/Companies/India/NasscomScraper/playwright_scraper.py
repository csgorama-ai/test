import sqlite3
import re
import os
from playwright.sync_api import sync_playwright

# Regular expression for finding emails
EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'

def extract_emails(html_content):
    """Extracts all emails from the given HTML string."""
    emails = set(re.findall(EMAIL_REGEX, html_content))
    # Filter out common false positives
    return [email for email in emails if not email.endswith(('.png', '.jpg', '.jpeg', '.gif', '.css', '.js', '.webp', '.svg'))]

def process_zero_email_companies():
    db_path = os.path.join(os.path.dirname(__file__), 'data', 'nasscom_companies.db')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Query companies with status 'done' (processed) but 0 emails found
    query = """
        SELECT c.id, c.link 
        FROM companies c
        JOIN scrape_queue q ON c.id = q.company_id
        WHERE q.status = 'done' AND q.emails_found = 0
    """
    
    cursor.execute(query)
    companies = cursor.fetchall()
    
    if not companies:
        print("No companies found with 0 emails.")
        conn.close()
        return

    print(f"Found {len(companies)} companies to re-process with Playwright.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36'
        )
        page = context.new_page()
        
        for company_id, url in companies:
            if not url or url.strip() == '':
                continue
                
            print(f"\nProcessing URL: {url} (Company ID: {company_id})")
            if not url.startswith('http'):
                url = 'http://' + url
                
            try:
                # Go to the website and wait until network is mostly idle 
                page.goto(url, wait_until='networkidle', timeout=15000)
                
                # Get the full rendered HTML, including <head> and <body>
                full_html = page.content()
                
                emails_found = extract_emails(full_html)
                
                if emails_found:
                    print(f"  -> Success! Found {len(emails_found)} emails: {', '.join(emails_found)}")
                    
                    # Update database with found emails
                    for email in emails_found:
                        # Insert into company_emails
                        try:
                            cursor.execute("""
                                INSERT OR IGNORE INTO company_emails (company_id, email, name, source_url, page_kind)
                                VALUES (?, ?, ?, ?, ?)
                            """, (company_id, email, '-', url, 'playwright_home'))
                        except Exception as e:
                            print(f"     Failed to insert email {email}: {e}")
                    
                    # Update scrape_queue
                    cursor.execute("""
                        UPDATE scrape_queue 
                        SET emails_found = ? 
                        WHERE company_id = ?
                    """, (len(emails_found), company_id))
                    
                    conn.commit()
                    
                else:
                    print("  -> Still 0 emails found.")
                    
            except Exception as e:
                print(f"  -> Error loading {url}: {e}")
                
        browser.close()
    
    conn.close()

if __name__ == "__main__":
    process_zero_email_companies()
