import asyncio, sqlite3, csv, io
from pathlib import Path
from playwright.async_api import async_playwright

CANADA_DB = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db')

CANADA_CSV_URLS = [
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/71239c89-fa93-4a11-a579-450f68e06aa7/download/tfwp_2024_q1_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/d7efd6bd-779a-4e2e-8488-299f1b0a8dbf/download/tfwp_2023_q4_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/ff2400e9-b5a5-430c-99d7-8efd9b50bdf9/download/tfwp_2023_q3_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/c59570ed-5d98-444c-bcfa-f27357e62057/download/tfwp_2023_q2_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/66d3a822-2632-4e0c-9fcf-bdfdd0b2ef0a/download/tfwp_2023_q1_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/a9ed0d27-9a4f-4d37-8ff8-e6b777174e90/download/tfwp_2022_q4_pos_eng.csv"
]

async def populate_canada():
    print("=== POPULATING FULL CANADA LMIA DATASET VIA PLAYWRIGHT ===")
    conn = sqlite3.connect(CANADA_DB)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS canada_sponsors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employer_name TEXT UNIQUE,
        province TEXT,
        city TEXT,
        occupation TEXT,
        website TEXT DEFAULT '',
        email TEXT DEFAULT '',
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
        source TEXT DEFAULT 'canada_lmia_scraper',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    conn.commit()

    total_new = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        page = await context.new_page()

        for idx, url in enumerate(CANADA_CSV_URLS, 1):
            print(f"[{idx}/{len(CANADA_CSV_URLS)}] Fetching {url.split('/')[-1]}...")
            try:
                response = await page.goto(url, timeout=60000)
                if response.status == 200:
                    raw_bytes = await response.body()
                    text = raw_bytes.decode('utf-8', errors='ignore')
                    reader = csv.reader(io.StringIO(text))
                    header = next(reader, None)
                    
                    added_this_quarter = 0
                    for row in reader:
                        if len(row) >= 3:
                            prov = row[0].strip() if len(row) > 0 else ''
                            name = row[2].strip() if len(row) > 2 else ''
                            city = row[3].strip() if len(row) > 3 else ''
                            occ = row[4].strip() if len(row) > 4 else ''
                            
                            if name and len(name) > 2 and 'employer' not in name.lower() and 'province' not in name.lower():
                                try:
                                    cursor.execute('''
                                    INSERT OR IGNORE INTO canada_sponsors (employer_name, province, city, occupation)
                                    VALUES (?, ?, ?, ?)
                                    ''', (name, prov, city, occ))
                                    if cursor.rowcount > 0:
                                        added_this_quarter += 1
                                except Exception:
                                    pass
                                    
                    conn.commit()
                    print(f"  -> Added {added_this_quarter} new unique Canadian employers from this quarter.")
                    total_new += added_this_quarter
                else:
                    print(f"  -> HTTP Error {response.status}")
            except Exception as exc:
                print(f"  -> Download error: {exc}")

        await browser.close()

    cursor.execute("SELECT COUNT(*) FROM canada_sponsors")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"CANADA LMIA POPULATION COMPLETE! Total unique employers in DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(populate_canada())
