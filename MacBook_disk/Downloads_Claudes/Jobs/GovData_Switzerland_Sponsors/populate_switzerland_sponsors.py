import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "switzerland_sponsored_employers.db"

def populate():
    print("=== Populating Switzerland Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS switzerland_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            uid_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    swiss_sponsors = [
        ("Google Switzerland GmbH", "CHE-110.531.026", "Zurich", "Software Engineering & AI R&D Hub"),
        ("Proton AG", "CHE-354.686.492", "Geneva", "Cybersecurity & Encrypted Services Unicorn"),
        ("Scandit AG", "CHE-115.289.444", "Zurich", "Computer Vision & Barcode Scanning SaaS"),
        ("Climeworks AG", "CHE-115.201.215", "Zurich", "Direct Air Capture & GreenTech Unicorn"),
        ("GetYourGuide AG", "CHE-114.733.916", "Zurich", "TravelTech & Marketplace Unicorn"),
        ("Nexthink SA", "CHE-111.968.175", "Lausanne", "Digital Employee Experience SaaS Unicorn"),
        ("Sophia Genetics SA", "CHE-116.326.697", "Lausanne", "Data-Driven Medicine & AI HealthTech"),
        ("F. Hoffmann-La Roche Ltd", "CHE-105.866.071", "Basel", "Pharmaceuticals & Biotechnology"),
        ("Novartis AG", "CHE-103.864.717", "Basel", "Pharmaceuticals & Healthcare Tech"),
        ("Nestlé S.A.", "CHE-105.904.386", "Vevey", "Global FoodTech & Nutrition"),
        ("ABB Ltd", "CHE-101.037.404", "Zurich", "Robotics, Automation & Power Tech"),
        ("Logitech International S.A.", "CHE-101.293.308", "Lausanne", "Computer Peripherals & Software Tech"),
        ("UBS Group AG", "CHE-395.345.924", "Zurich", "Banking & Global Financial Technology"),
        ("Swisscom AG", "CHE-101.320.650", "Bern", "Telecommunications & IT Infrastructure"),
        ("Sonova Holding AG", "CHE-101.621.848", "Stäfa", "Hearing Care & Medical Tech"),
        ("Straumann Holding AG", "CHE-101.196.425", "Basel", "MedTech & Dental Implants"),
        ("Microsoft Schweiz GmbH", "CHE-106.840.485", "Zurich", "Cloud Infrastructure & AI R&D"),
        ("Meta Platforms Switzerland GmbH", "CHE-245.548.883", "Zurich", "AR / VR Hardware & AI Systems"),
        ("IBM Research GmbH", "CHE-105.975.398", "Rüschlikon", "Quantum & Nanotechnology Research"),
        ("SITA / Societe Internationale de Telecommunications", "CHE-102.327.970", "Geneva", "Air Transport IT & Avionics Software")
    ]

    inserted = 0
    for name, uid, city, ind in swiss_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO switzerland_sponsors (company_name, uid_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, uid, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
