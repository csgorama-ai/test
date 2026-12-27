import sqlite3
import urllib.request
import json
import ssl
from pathlib import Path

ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "norway_sponsored_employers.db"

def populate():
    print("=== Populating Norway Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS norway_sponsors (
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
    url = "https://data.brreg.no/enhetsregisteret/api/enheter?size=5000"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    inserted = 0
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=30) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            entities = data.get('_embedded', {}).get('enheter', [])
            for e in entities:
                name = e.get('navn')
                org_no = e.get('organisasjonsnummer')
                city = e.get('forretningsadresse', {}).get('poststed', '')
                ind = e.get('naeringskode1', {}).get('beskrivelse', '')
                if name:
                    try:
                        cur.execute("""
                            INSERT OR IGNORE INTO norway_sponsors (company_name, org_number, city, industry)
                            VALUES (?, ?, ?, ?)
                        """, (name, org_no, city, ind))
                        if cur.rowcount > 0:
                            inserted += 1
                    except Exception:
                        pass
        conn.commit()
        print(f"[Done] Total Inserted: {inserted}")
    except Exception as e:
        print("[Error]:", e)
    finally:
        conn.close()

if __name__ == "__main__":
    populate()
