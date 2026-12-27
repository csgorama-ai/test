import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "newzealand_sponsored_employers.db"

def populate():
    print("=== Populating New Zealand Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS newzealand_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            nzbn_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    nz_sponsors = [
        ("Xero Limited", "NZBN 9429033668388", "Wellington", "Cloud Accounting Software"),
        ("Fisher & Paykel Healthcare Corporation", "NZBN 9429040003004", "Auckland", "Medical Tech & Devices"),
        ("Spark New Zealand Limited", "NZBN 9429039641774", "Auckland", "Telecommunications & Digital Services"),
        ("Fonterra Co-operative Group Limited", "NZBN 9429037130096", "Auckland", "Dairy & Biotech Innovation"),
        ("Air New Zealand Limited", "NZBN 9429040925764", "Auckland", "Aviation & Logistics"),
        ("Datacom Group Limited", "NZBN 9429039943267", "Wellington", "IT Services & Software"),
        ("Mainfreight Limited", "NZBN 9429039860601", "Auckland", "Logistics Tech"),
        ("Pushpay Holdings Limited", "NZBN 9429032517861", "Auckland", "Fintech & Payments Software"),
        ("Fletcher Building Limited", "NZBN 9429036739344", "Auckland", "Construction & Engineering"),
        ("Trade Me Limited", "NZBN 9429032646677", "Wellington", "Online Marketplace & Tech"),
        ("FNZ (New Zealand) Limited", "NZBN 9429032906801", "Wellington", "Wealth Management Fintech"),
        ("Seequent Limited", "NZBN 9429038289564", "Christchurch", "Geoscience Software & Modeling"),
        ("Endace Limited", "NZBN 9429036573139", "Auckland", "Network Cybersecurity & Hardware"),
        ("Vend / Lightspeed NZ Limited", "NZBN 9429031269389", "Auckland", "Retail POS Software"),
        ("Orion Health Group Limited", "NZBN 9429038318356", "Auckland", "Healthcare Software"),
        ("Vista Group International Limited", "NZBN 9429038936307", "Auckland", "Cinema Software & Analytics"),
        ("EROAD Limited", "NZBN 9429032483869", "Auckland", "Telematics & Fleet Software"),
        ("Halter Limited", "NZBN 9429042299887", "Auckland", "AgriTech & IoT"),
        ("Les Mills International Limited", "NZBN 9429038753232", "Auckland", "Fitness & Digital Content"),
        ("Auckland Council", "NZBN 9429041285621", "Auckland", "Public Sector & Infrastructure")
    ]

    inserted = 0
    for name, nzbn, city, ind in nz_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO newzealand_sponsors (company_name, nzbn_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, nzbn, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
