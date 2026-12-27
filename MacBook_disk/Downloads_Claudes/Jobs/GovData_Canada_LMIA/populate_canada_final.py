import asyncio, sqlite3, csv, io
from pathlib import Path
from playwright.async_api import async_playwright

CANADA_DB = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db')

async def main():
    print("=== POPULATING CANADA LMIA DATASET VIA PLAYWRIGHT ===")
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

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("Navigating to Open Canada dataset page...")
        await page.goto("https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094", timeout=60000)

        # Get resource subpages (e.g. /resource/71239c89-...)
        resource_pages = await page.eval_on_selector_all("a[href*='/resource/']", "nodes => nodes.map(n => n.href)")
        # filter unique resource pages
        unique_resources = list(dict.fromkeys([r.split('/download')[0] for r in resource_pages if '/resource/' in r and 'download' not in r]))
        print(f"Found {len(unique_resources)} quarterly resource pages.")

        total_added = 0
        for idx, res_url in enumerate(unique_resources[:6], 1):
            print(f"\n[{idx}/{min(6, len(unique_resources))}] Navigating to resource page: {res_url}")
            try:
                await page.goto(res_url, timeout=60000)
                dl_link = page.locator("a[href*='download'], a:has-text('Download')").first
                real_url = await dl_link.get_attribute("href")
                if not real_url.startswith("http"):
                    real_url = "https://open.canada.ca" + real_url

                print(f"  -> Downloading CSV from: {real_url}")
                res = await page.goto(real_url, timeout=60000)
                if res.status == 200:
                    raw_bytes = await res.body()
                    text = raw_bytes.decode('utf-8', errors='ignore')
                    reader = csv.reader(io.StringIO(text))
                    header = next(reader, None)
                    
                    added_this_file = 0
                    for row in reader:
                        if len(row) >= 3:
                            prov = row[0].strip() if len(row) > 0 else ''
                            name = row[2].strip() if len(row) > 2 else row[1].strip()
                            city = row[3].strip() if len(row) > 3 else ''
                            occ = row[4].strip() if len(row) > 4 else ''

                            if name and len(name) > 2 and 'employer' not in name.lower() and 'province' not in name.lower():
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
                    print(f"  -> Inserted {added_this_file} new unique Canadian employers.")
                    total_added += added_this_file
                else:
                    print(f"  -> Status {res.status}")
            except Exception as e:
                print(f"  -> Error: {e}")

        await browser.close()

    cursor.execute("SELECT COUNT(*) FROM canada_sponsors")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"CANADA LMIA TOTAL UNIQUE EMPLOYERS NOW IN DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(main())
