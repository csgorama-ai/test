import urllib.request, sqlite3, openpyxl, sys
from pathlib import Path

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B')
PROJECT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = PROJECT_DIR / 'data'
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / 'us_h1b_employers.db'
XLSX_PATH = DATA_DIR / 'us_lca_disclosure_2026.xlsx'

url = 'https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q3.xlsx'

print('=== Downloading US DOL LCA Disclosure Dataset (251 MB) ===')
headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

if not XLSX_PATH.exists() or XLSX_PATH.stat().st_size < 1000000:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as response, open(XLSX_PATH, 'wb') as out:
        chunk_size = 1024 * 1024
        downloaded = 0
        while True:
            chunk = response.read(chunk_size)
            if not chunk:
                break
            out.write(chunk)
            downloaded += len(chunk)
            print(f'Downloaded {downloaded // (1024*1024)} MB...', end='\r')
    print(f'\nDownloaded US DOL Dataset ({XLSX_PATH.stat().st_size} bytes)')
else:
    print(f'File already downloaded ({XLSX_PATH.stat().st_size} bytes)')

# Initialize Database
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
cursor.execute('''
CREATE TABLE IF NOT EXISTS h1b_employers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employer_name TEXT UNIQUE,
    email TEXT,
    city TEXT,
    state TEXT,
    job_title TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')
conn.commit()
conn.close()
print(f'Database initialized at {DB_PATH}')
