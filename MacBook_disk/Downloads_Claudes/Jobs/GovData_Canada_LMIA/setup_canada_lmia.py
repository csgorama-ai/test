import asyncio, sqlite3, csv
from pathlib import Path
from playwright.async_api import async_playwright

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA')
PROJECT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = PROJECT_DIR / 'data'
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / 'canada_lmia_employers.db'
CSV_PATH = DATA_DIR / 'canada_lmia_sponsors.csv'

print(f'=== Setting up Canada LMIA Government Employer Project at {PROJECT_DIR} ===')

async def fetch_canada_lmia():
    print('Downloading official Open Government Canada LMIA dataset via Playwright...')
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64)')
        page = await context.new_page()
        
        await page.goto('https://open.canada.ca/data/en/dataset/e8745431-b659-4ae5-89f5-8cb6444857b2', wait_until='domcontentloaded')
        await page.wait_for_timeout(3000)
        
        links = page.locator("a[href*='.csv'], a[href*='.xlsx']")
        count = await links.count()
        print(f'Found {count} LMIA dataset links on Open Government Canada page')
        
        download_url = None
        for i in range(count):
            href = await links.nth(i).get_attribute('href')
            if href and ('.csv' in href or '.xlsx' in href):
                download_url = href
                print(f'  Target Canada dataset URL: {download_url}')
                break
                
        if download_url:
            response = await page.request.get(download_url)
            content = await response.body()
            with open(CSV_PATH, 'wb') as f:
                f.write(content)
            print(f'Downloaded Canada Dataset ({len(content)} bytes) to {CSV_PATH}')
            
        await browser.close()

asyncio.run(fetch_canada_lmia())

# Build SQLite Database
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
cursor.execute('''
CREATE TABLE IF NOT EXISTS canada_sponsors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employer_name TEXT UNIQUE,
    province TEXT,
    city TEXT,
    occupation TEXT,
    approved_positions INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')

if CSV_PATH.exists() and CSV_PATH.stat().st_size > 0:
    count = 0
    with open(CSV_PATH, 'r', encoding='utf-8', errors='ignore') as f:
        reader = csv.reader(f)
        header = next(reader, None)
        for row in reader:
            if len(row) >= 2:
                name = row[0].strip()
                prov = row[1].strip() if len(row) > 1 else ''
                city = row[2].strip() if len(row) > 2 else ''
                occ = row[3].strip() if len(row) > 3 else ''
                if name and len(name) > 2:
                    try:
                        cursor.execute('''
                        INSERT OR IGNORE INTO canada_sponsors (employer_name, province, city, occupation)
                        VALUES (?, ?, ?, ?)
                        ''', (name, prov, city, occ))
                        count += cursor.rowcount
                    except Exception:
                        pass
    conn.commit()
    print(f'Imported {count} unique Canadian hiring employers into {DB_PATH}')

conn.close()
