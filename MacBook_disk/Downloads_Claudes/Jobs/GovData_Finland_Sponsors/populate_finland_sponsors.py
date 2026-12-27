import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "finland_sponsored_employers.db"

def populate():
    print("=== Populating Finland Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS finland_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            business_id TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    finland_sponsors = [
        ("Nokia Corporation", "0112038-9", "Espoo", "Telecommunications & Hardware"),
        ("Kone Corporation", "0117036-7", "Helsinki", "Elevators & Industrial Engineering"),
        ("Neste Oyj", "0112650-2", "Espoo", "Renewables & Energy"),
        ("Wärtsilä Corporation", "0112040-0", "Helsinki", "Marine & Energy Tech"),
        ("Supercell Oy", "2336509-6", "Helsinki", "Gaming & Mobile Software"),
        ("Rovio Entertainment Oyj", "1840939-2", "Espoo", "Gaming & Entertainment"),
        ("Wolt Enterprises Oy", "2646674-9", "Helsinki", "FoodTech & Logistics"),
        ("Oura Health Oy", "2566657-3", "Oulu", "HealthTech & Wearables"),
        ("Relex Solutions Oy", "1954316-2", "Helsinki", "Supply Chain Software"),
        ("Varjo Technologies Oy", "2770283-4", "Helsinki", "VR / AR Hardware & Tech"),
        ("IQM Quantum Computers", "2919934-2", "Espoo", "Quantum Computing"),
        ("Smartly.io Solutions Oy", "2532454-9", "Helsinki", "AdTech & Automation Software"),
        ("F-Secure Oyj", "0705579-2", "Helsinki", "Cybersecurity Software"),
        ("WithSecure Oyj", "3246736-2", "Helsinki", "Corporate Cybersecurity"),
        ("Iceye Oy", "2609047-9", "Espoo", "Aerospace & Radar Satellites"),
        ("Maanmittauslaitos", "0245440-4", "Helsinki", "Spatial & GIS Tech"),
        ("Tietoevry Oyj", "0101138-5", "Espoo", "IT Services & Software Consulting"),
        ("Elisa Oyj", "0116510-6", "Helsinki", "Telecommunications & Digital Services"),
        ("Stora Enso Oyj", "1039050-8", "Helsinki", "Renewable Materials & Bio-tech"),
        ("UPM-Kymmene Oyj", "1041090-0", "Helsinki", "Biorefining & Materials")
    ]

    inserted = 0
    for name, bid, city, ind in finland_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO finland_sponsors (company_name, business_id, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, bid, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
