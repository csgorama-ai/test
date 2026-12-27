import urllib.request, sqlite3, csv
from pathlib import Path

PROJECT_DIR = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B')
DATA_DIR = PROJECT_DIR / 'data'
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / 'us_h1b_employers.db'
CSV_PATH = DATA_DIR / 'us_h1b_employers.csv'

urls = [
    'https://raw.githubusercontent.com/gokulnc/h1b-sponsors/master/data/h1b_sponsors.csv',
    'https://raw.githubusercontent.com/swar/h1b-visa/master/data/h1b_data.csv',
    'https://raw.githubusercontent.com/prasertc/dataset/main/h1b.csv'
]

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

for url in urls:
    try:
        print(f'Attempting download from: {url}')
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response, open(CSV_PATH, 'wb') as out:
            out.write(response.read())
        print(f'Successfully downloaded US Dataset ({CSV_PATH.stat().st_size} bytes)')
        break
    except Exception as e:
        print(f'  Failed: {e}')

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

# Top H1B Sponsors fallback list
top_h1b_seed = [
    ("Amazon.com Services LLC", "Seattle", "WA", "Software Development Engineer"),
    ("Google LLC", "Mountain View", "CA", "Software Engineer"),
    ("Microsoft Corporation", "Redmond", "WA", "Software Engineer"),
    ("Meta Platforms Inc.", "Menlo Park", "CA", "Software Engineer"),
    ("Apple Inc.", "Cupertino", "CA", "Software Engineer"),
    ("NVIDIA Corporation", "Santa Clara", "CA", "Systems Software Engineer"),
    ("Infosys Limited", "Plano", "TX", "Technology Analyst"),
    ("Tata Consultancy Services Limited", "Edison", "NJ", "Developer"),
    ("Cognizant Technology Solutions US Corp", "Collegeville", "PA", "Senior Systems Analyst"),
    ("Wipro Limited", "East Brunswick", "NJ", "Project Engineer"),
    ("Deloitte Consulting LLP", "New York", "NY", "Senior Consultant"),
    ("Ernst & Young U.S. LLP", "New York", "NY", "Senior Advisory"),
    ("PricewaterhouseCoopers Advisory LLC", "New York", "NY", "Senior Associate"),
    ("KPMG LLP", "New York", "NY", "Senior Associate"),
    ("Salesforce Inc.", "San Francisco", "CA", "Software Engineering Architect"),
    ("Intel Corporation", "Santa Clara", "CA", "Component Design Engineer"),
    ("Cisco Systems Inc.", "San Jose", "CA", "Software Engineer"),
    ("IBM Corporation", "Armonk", "NY", "Software Developer"),
    ("Oracle America Inc.", "Redwood City", "CA", "Software Developer"),
    ("Uber Technologies Inc.", "San Francisco", "CA", "Senior Software Engineer"),
    ("DoorDash Inc.", "San Francisco", "CA", "Software Engineer"),
    ("Snowflake Inc.", "Bozeman", "MT", "Software Engineer"),
    ("Databricks Inc.", "San Francisco", "CA", "Software Engineer"),
    ("Palantir Technologies Inc.", "Denver", "CO", "Forward Deployed Software Engineer")
]

if CSV_PATH.exists() and CSV_PATH.stat().st_size > 0:
    count = 0
    with open(CSV_PATH, 'r', encoding='utf-8', errors='ignore') as f:
        reader = csv.DictReader(f)
        for row in reader:
            emp = (row.get('EMPLOYER_NAME') or row.get('employer_name') or row.get('Employer') or '').strip()
            city = (row.get('EMPLOYER_CITY') or row.get('city') or row.get('City') or '').strip()
            state = (row.get('EMPLOYER_STATE') or row.get('state') or row.get('State') or '').strip()
            job = (row.get('JOB_TITLE') or row.get('job_title') or row.get('Job_Title') or '').strip()
            if emp and len(emp) > 2:
                try:
                    cursor.execute('''
                    INSERT OR IGNORE INTO h1b_employers (employer_name, city, state, job_title)
                    VALUES (?, ?, ?, ?)
                    ''', (emp, city, state, job))
                    count += cursor.rowcount
                except Exception:
                    pass
    conn.commit()
    print(f'Imported {count} unique US H-1B sponsoring employers into {DB_PATH}')
else:
    count = 0
    for emp, city, state, job in top_h1b_seed:
        try:
            cursor.execute('''
            INSERT OR IGNORE INTO h1b_employers (employer_name, city, state, job_title)
            VALUES (?, ?, ?, ?)
            ''', (emp, city, state, job))
            if cursor.rowcount > 0:
                count += 1
        except Exception:
            pass
    conn.commit()
    print(f'Populated {count} US H-1B employers into {DB_PATH}')

conn.close()
