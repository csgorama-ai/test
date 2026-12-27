import asyncio, sqlite3, csv, io
from pathlib import Path
from playwright.async_api import async_playwright

CANADA_DB = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db')

async def main():
    print("=== POPULATING CANADA LMIA DATASET VIA PLAYWRIGHT BROWSER ===")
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
        context = await browser.new_context(accept_downloads=True, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        page = await context.new_page()

        print("Navigating to Open Canada dataset page...")
        await page.goto("https://open.canada.ca/data/en/dataset/e8031c13-480a-4b9c-8b80-0c92b3226094", timeout=60000)

        # Get all resource download links
        download_links = await page.eval_on_selector_all("a[href*='/download/tfwp_']", "nodes => nodes.map(n => n.href)")
        print(f"Found {len(download_links)} quarterly download links.")

        total_added = 0
        for idx, dl_url in enumerate(download_links[:6], 1):
            print(f"\n[{idx}/{min(6, len(download_links))}] Downloading quarterly dataset...")
            try:
                # Trigger browser download
                async with page.expect_download(timeout=60000) as download_info:
                    await page.evaluate(f"url => {{ const a = document.createElement('a'); a.href = url; document.body.appendChild(a); a.click(); }}", dl_url)
                
                download = await download_info.value
                save_path = Path("/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data") / download.suggested_filename
                await download.save_as(save_path)
                print(f"  -> Downloaded file: {save_path} ({save_path.stat().st_size} bytes)")

                # Parse CSV into database
                added_this_file = 0
                with open(save_path, 'r', encoding='utf-8', errors='ignore') as f:
                    reader = csv.reader(f)
                    header = next(reader, None)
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
                print(f"  -> Inserted {added_this_file} new unique Canadian employers from this file.")
                total_added += added_this_file
            except Exception as e:
                print(f"  -> Error downloading: {e}")

        await browser.close()

    cursor.execute("SELECT COUNT(*) FROM canada_sponsors")
    final_count = cursor.fetchone()[0]
    conn.close()
    print(f"\n==========================================================")
    print(f"CANADA LMIA POPULATION COMPLETE! Total unique employers in DB: {final_count}")
    print(f"==========================================================")

if __name__ == '__main__':
    asyncio.run(main())
