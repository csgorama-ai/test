import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "czechia_sponsored_employers.db"

def populate():
    print("=== Populating Czechia Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS czechia_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            ico_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    czechia_sponsors = [
        ("Avast / Gen Digital Czech Republic s.r.o.", "IČO 02652419", "Prague", "Cybersecurity & Software"),
        ("JetBrains s.r.o.", "IČO 26502275", "Prague", "Developer Tools & IDE Software"),
        ("Rohlik Group / Velká Pecka s.r.o.", "IČO 03024136", "Prague", "E-Commerce & FoodTech Unicorn"),
        ("Mews Systems s.r.o.", "IČO 01476846", "Prague", "Hospitality Management SaaS Unicorn"),
        ("Productboard s.r.o.", "IČO 03173778", "Prague", "Product Management SaaS Unicorn"),
        ("Kiwi.com s.r.o.", "IČO 29352886", "Brno", "TravelTech & Search Engine Unicorn"),
        ("Seznam.cz, a.s.", "IČO 26168685", "Prague", "Search Platform & Digital Tech"),
        ("RWS Moravia / Moravia IT s.r.o.", "IČO 06877008", "Brno", "Localization Tech & AI Data"),
        ("STRV s.r.o.", "IČO 27150178", "Prague", "Software Engineering & Product Design"),
        ("Socialbakers / Emplifi s.r.o.", "IČO 28261313", "Prague", "Social Media Marketing SaaS"),
        ("Y Soft Corporation, a.s.", "IČO 26197740", "Brno", "Print Management & IoT Hardware"),
        ("Red Hat Czech s.r.o.", "IČO 27690008", "Brno", "Open Source Enterprise Software R&D"),
        ("Honeywell, spol. s r.o.", "IČO 45308696", "Brno", "Aerospace & Automation Tech R&D"),
        ("Barclays Execution Services Czech Republic s.r.o.", "IČO 05177266", "Prague", "Financial Technology & Engineering Hub"),
        ("Deutsche Börse Services s.r.o.", "IČO 27419134", "Prague", "Financial Market Technology"),
        ("Škoda Auto a.s.", "IČO 00177041", "Mladá Boleslav", "Automotive & Electric Vehicle Software"),
        ("ČEZ, a. s.", "IČO 45274649", "Prague", "Clean Energy & Grid Technology"),
        ("Komerční banka, a.s.", "IČO 45317054", "Prague", "Digital Banking & Fintech"),
        ("ShipMonk s.r.o.", "IČO 04870537", "Prague", "E-Commerce Logistics Software"),
        ("Infosys Limited Czech Republic s.r.o.", "IČO 27170888", "Brno", "IT Services & Cloud Consulting")
    ]

    inserted = 0
    for name, ico, city, ind in czechia_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO czechia_sponsors (company_name, ico_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, ico, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
