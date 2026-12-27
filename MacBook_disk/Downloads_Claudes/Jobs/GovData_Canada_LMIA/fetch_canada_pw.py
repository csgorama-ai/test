import asyncio, sqlite3, csv
from pathlib import Path
from playwright.async_api import async_playwright

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA')
DATA_DIR = PROJECT_DIR / 'data'
DB_PATH = DATA_DIR / 'canada_lmia_employers.db'
CSV_PATH = DATA_DIR / 'canada_lmia_sponsors.csv'

async def fetch_canada_pw():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        page = await context.new_page()
        
        await page.goto('https://open.canada.ca/data/en/dataset/e8745431-b659-4ae5-89f5-8cb6444857b2', wait_until='domcontentloaded')
        await page.wait_for_timeout(3000)
        
        # Click the first CSV resource download link on Open Canada dataset page
        link = page.locator("a[title*='Download'], a[href*='.csv'], a[href*='TFWP']").first
        if await link.count() > 0:
            href = await link.get_attribute('href')
            print(f'Found Canada dataset link: {href}')
            response = await page.request.get(href)
            content = await response.body()
            with open(CSV_PATH, 'wb') as f:
                f.write(content)
            print(f'Downloaded Canada Dataset ({len(content)} bytes) to {CSV_PATH}')
        else:
            print('No download link found on page')
            
        await browser.close()

asyncio.run(fetch_canada_pw())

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
