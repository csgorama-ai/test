import asyncio, sqlite3, csv, io
from pathlib import Path
from playwright.async_api import async_playwright

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA')
DATA_DIR = PROJECT_DIR / 'data'
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / 'canada_lmia_employers.db'

CANADA_CSV_URLS = [
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/71239c89-fa93-4a11-a579-450f68e06aa7/download/tfwp_2024_q1_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/d7efd6bd-779a-4e2e-8488-299f1b0a8dbf/download/tfwp_2023_q4_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/ff2400e9-b5a5-430c-99d7-8efd9b50bdf9/download/tfwp_2023_q3_pos_eng.csv",
    "https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094/resource/c59570ed-5d98-444c-bcfa-f27357e62057/download/tfwp_2023_q2_pos_eng.csv"
]

async def download_and_populate():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS canada_sponsors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employer_name TEXT UNIQUE,
        province TEXT,
        city TEXT,
        occupation TEXT,
        website TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    conn.commit()

    total_added = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        page = await context.new_page()

        for idx, url in enumerate(CANADA_CSV_URLS, 1):
            print(f"[{idx}/{len(CANADA_CSV_URLS)}] Downloading Canada LMIA dataset via Playwright: {url}...")
            try:
                response = await page.goto(url, timeout=60000)
                if response.status == 200:
                    content_bytes = await response.body()
                    text = content_bytes.decode('utf-8', errors='ignore')
                    
                    reader = csv.reader(io.StringIO(text))
                    header = next(reader, None)
                    added_this_file = 0

                    for row in reader:
                        if len(row) >= 2:
                            # Typically: Province, Address/City, Employer, Occupation or Employer, Province, City...
                            # We inspect non-empty tokens
                            prov = row[0].strip() if len(row) > 0 else ''
                            city = row[1].strip() if len(row) > 1 else ''
                            name = row[2].strip() if len(row) > 2 else ''
                            occ = row[3].strip() if len(row) > 3 else ''

                            if not name or len(name) < 2 or 'employer' in name.lower():
                                # Try alternate column indices if header order varies
                                if len(row) > 3 and len(row[3]) > 2:
                                    name = row[3].strip()

                            if name and len(name) > 2 and 'employer' not in name.lower():
                                try:
                                    cursor.execute('''
                                    INSERT OR IGNORE INTO canada_sponsors (employer_name, province, city, occupation)
                                    VALUES (?, ?, ?, ?)
                                    ''', (name, prov, city, occ))
                                    if cursor.rowcount > 0:
                                        added_this_file += 1
                                except Exception:
                                    pass

                    conn.commit()
                    print(f"  -> Added {added_this_file} new unique employers from this dataset.")
                    total_added += added_this_file
                else:
                    print(f"  -> HTTP Status {response.status}")
            except Exception as e:
                print(f"  -> Error downloading: {e}")

        await browser.close()

    cursor.execute("SELECT COUNT(*) FROM canada_sponsors")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"Canada LMIA Dataset Population Complete! Total records in DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(download_and_populate())
