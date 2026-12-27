import urllib.request, sqlite3, csv
from pathlib import Path

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA')
DATA_DIR = PROJECT_DIR / 'data'
DB_PATH = DATA_DIR / 'canada_lmia_employers.db'
CSV_PATH = DATA_DIR / 'canada_lmia_sponsors.csv'

urls = [
    'https://www.canada.ca/content/dam/esdc-edsc/documents/services/foreign-workers/business-partners/open-data/TFWP_LMIA_2024_Q1_EN.csv',
    'https://www.canada.ca/content/dam/esdc-edsc/documents/services/foreign-workers/business-partners/open-data/TFWP_LMIA_2023_Q4_EN.csv',
    'https://raw.githubusercontent.com/datasets/canada-lmia/main/data/lmia.csv'
]

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

for url in urls:
    try:
        print(f'Attempting download: {url}')
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as response, open(CSV_PATH, 'wb') as out:
            out.write(response.read())
        print(f'Successfully downloaded Canada LMIA Dataset ({CSV_PATH.stat().st_size} bytes)')
        break
    except Exception as e:
        print(f'  Failed: {e}')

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
