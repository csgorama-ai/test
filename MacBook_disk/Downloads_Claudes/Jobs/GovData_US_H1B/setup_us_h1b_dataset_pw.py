import asyncio, sqlite3, openpyxl, io
from pathlib import Path
from playwright.async_api import async_playwright

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B')
DATA_DIR = PROJECT_DIR / 'data'
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / 'us_h1b_employers.db'

US_H1B_URLS = [
    "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2024_Q3.xlsx",
    "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2024_Q2.xlsx",
    "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2023_Q4.xlsx"
]

async def download_and_populate_us():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS h1b_employers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employer_name TEXT UNIQUE,
        website TEXT DEFAULT '',
        email TEXT DEFAULT '',
        phone TEXT DEFAULT '',
        city TEXT DEFAULT '',
        state TEXT DEFAULT '',
        job_title TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS company_emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER,
        company_name TEXT,
        website TEXT,
        email TEXT UNIQUE,
        source TEXT DEFAULT 'us_h1b_scraper',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    conn.commit()

    total_added = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        page = await context.new_page()

        for idx, url in enumerate(US_H1B_URLS, 1):
            print(f"[{idx}/{len(US_H1B_URLS)}] Downloading US H-1B dataset via Playwright: {url}...")
            try:
                response = await page.goto(url, timeout=90000)
                if response.status == 200:
                    content_bytes = await response.body()
                    print(f"  -> Downloaded {len(content_bytes)} bytes. Parsing Excel data...")
                    
                    wb = openpyxl.load_workbook(io.BytesIO(content_bytes), read_only=True)
                    sheet = wb.active
                    
                    rows_iter = sheet.iter_rows(values_only=True)
                    header = [str(c).upper() if c else '' for c in next(rows_iter, [])]
                    
                    # Find column indices
                    emp_idx = -1
                    city_idx = -1
                    state_idx = -1
                    job_idx = -1
                    
                    for i, col_name in enumerate(header):
                        if 'EMPLOYER_NAME' in col_name or 'EMPLOYER_BUSINESS_NAME' in col_name:
                            emp_idx = i
                        elif 'EMPLOYER_CITY' in col_name:
                            city_idx = i
                        elif 'EMPLOYER_STATE' in col_name:
                            state_idx = i
                        elif 'JOB_TITLE' in col_name:
                            job_idx = i
                            
                    if emp_idx == -1:
                        # Fallback to column 5 or 6
                        emp_idx = 5
                        
                    added_this_file = 0
                    for row in rows_iter:
                        if len(row) > emp_idx:
                            emp = str(row[emp_idx] or '').strip()
                            city = str(row[city_idx] or '').strip() if city_idx != -1 and len(row) > city_idx else ''
                            state = str(row[state_idx] or '').strip() if state_idx != -1 and len(row) > state_idx else ''
                            job = str(row[job_idx] or '').strip() if job_idx != -1 and len(row) > job_idx else ''
                            
                            if emp and len(emp) > 2 and 'EMPLOYER' not in emp.upper():
                                try:
                                    cursor.execute('''
                                    INSERT OR IGNORE INTO h1b_employers (employer_name, city, state, job_title)
                                    VALUES (?, ?, ?, ?)
                                    ''', (emp, city, state, job))
                                    if cursor.rowcount > 0:
                                        added_this_file += 1
                                except Exception:
                                    pass
                                    
                    conn.commit()
                    wb.close()
                    print(f"  -> Added {added_this_file} new unique US H-1B employers from this dataset.")
                    total_added += added_this_file
                    break # Usually 1 full dataset contains tens of thousands of records
                else:
                    print(f"  -> HTTP Status {response.status}")
            except Exception as e:
                print(f"  -> Error: {e}")

        await browser.close()

    cursor.execute("SELECT COUNT(*) FROM h1b_employers")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"US H-1B Dataset Population Complete! Total records in DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(download_and_populate_us())
