import sqlite3
import urllib.request
import json
import ssl
from pathlib import Path

ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "sweden_sponsored_employers.db"

def populate():
    print("=== Populating Sweden Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sweden_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            org_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    keywords = ["Software", "Engineer", "AB", "Tech", "Consulting", "System"]
    inserted = 0
    for kw in keywords:
        url = f"https://jobsearch.api.jobtechdev.se/search?q={kw}&limit=100"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                hits = data.get('hits', [])
                for h in hits:
                    emp = h.get('employer', {})
                    name = emp.get('name')
                    org_no = emp.get('organization_number')
                    city = h.get('workplace_address', {}).get('municipality', '')
                    ind = h.get('occupation_group', {}).get('label', '')
                    if name:
                        try:
                            cur.execute("""
                                INSERT OR IGNORE INTO sweden_sponsors (company_name, org_number, city, industry)
                                VALUES (?, ?, ?, ?)
                            """, (name, org_no, city, ind))
                            if cur.rowcount > 0:
                                inserted += 1
                        except Exception:
                            pass
        except Exception as e:
            print(f"Error fetching {kw}: {e}")
    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
