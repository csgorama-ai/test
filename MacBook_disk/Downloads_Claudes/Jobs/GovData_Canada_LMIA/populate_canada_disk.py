import asyncio, sqlite3, csv, os
from pathlib import Path
from playwright.async_api import async_playwright

DATA_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data')
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / 'canada_lmia_employers.db'

async def download_all_canada_csvs():
    print("=== DOWNLOADING CANADA LMIA CSVS TO DISK ===")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(accept_downloads=True, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        page = await context.new_page()

        await page.goto("https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094", timeout=60000)
        
        # Extract resource page links
        resource_urls = await page.eval_on_selector_all("a[href*='/resource/']", "nodes => nodes.map(n => n.href)")
        clean_resources = list(dict.fromkeys([r for r in resource_urls if '/resource/' in r and 'download' not in r]))
        print(f"Found {len(clean_resources)} resource pages.")

        for idx, res_url in enumerate(clean_resources[:8], 1):
            try:
                print(f"[{idx}] Opening resource page: {res_url}...")
                await page.goto(res_url, timeout=60000)
                
                download_btn = page.locator("a:has-text('Download')").first
                if await download_btn.count() > 0:
                    async with page.expect_download(timeout=60000) as download_info:
                        await download_btn.click()
                    download = await download_info.value
                    dest = DATA_DIR / download.suggested_filename
                    await download.save_as(dest)
                    print(f"  -> Saved file: {dest} ({dest.stat().st_size} bytes)")
            except Exception as e:
                print(f"  -> Download error: {e}")

        await browser.close()

def parse_all_csvs_into_db():
    print("\n=== PARSING ALL DOWNLOADED CSVS INTO SQLITE ===")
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
        email TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    csv_files = list(DATA_DIR.glob("*.csv"))
    print(f"Found {len(csv_files)} CSV files in {DATA_DIR}")

    total_added = 0
    for csv_file in csv_files:
        print(f"Parsing {csv_file.name}...")
        added_file = 0
        with open(csv_file, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.reader(f)
            header = [c.lower() for c in (next(reader, []) or [])]
            
            # Find column indices dynamically
            prov_idx = 0
            emp_idx = 2
            city_idx = 3
            occ_idx = 4

            for i, col in enumerate(header):
                if 'employer' in col:
                    emp_idx = i
                elif 'province' in col or 'territory' in col:
                    prov_idx = i
                elif 'address' in col or 'city' in col or 'location' in col:
                    city_idx = i
                elif 'occupation' in col or 'noc' in col:
                    occ_idx = i

            for row in reader:
                if len(row) > emp_idx:
                    name = row[emp_idx].strip()
                    prov = row[prov_idx].strip() if len(row) > prov_idx else ''
                    city = row[city_idx].strip() if len(row) > city_idx else ''
                    occ = row[occ_idx].strip() if len(row) > occ_idx else ''

                    if name and len(name) > 2 and 'employer' not in name.lower():
                        try:
                            cursor.execute('''
                            INSERT OR IGNORE INTO canada_sponsors (employer_name, province, city, occupation)
                            VALUES (?, ?, ?, ?)
                            ''', (name, prov, city, occ))
                            if cursor.rowcount > 0:
                                added_file += 1
                        except Exception:
                            pass
        conn.commit()
        print(f"  -> Inserted {added_file} new unique employers.")
        total_added += added_file

    cursor.execute("SELECT COUNT(*) FROM canada_sponsors")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"CANADA LMIA PARSING COMPLETE! Total unique employers in DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(download_all_canada_csvs())
    parse_all_csvs_into_db()
