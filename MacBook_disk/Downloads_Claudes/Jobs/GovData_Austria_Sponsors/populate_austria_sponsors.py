import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "austria_sponsored_employers.db"

def populate():
    print("=== Populating Austria Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS austria_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            fn_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    austria_sponsors = [
        ("Dynatrace Austria GmbH", "FN 260580s", "Linz", "Software Intelligence & Cloud AI"),
        ("Bitpanda GmbH", "FN 423926k", "Vienna", "Fintech & Crypto Infrastructure"),
        ("GoStudent GmbH", "FN 452674t", "Vienna", "EdTech Unicorn & Online Learning"),
        ("Red Bull GmbH", "FN 56247t", "Fuschl am See", "Global Brand & Media Tech"),
        ("Refurbed GmbH", "FN 469792w", "Vienna", "Refurbished Tech Marketplace"),
        ("PlanRadar GmbH", "FN 401678v", "Vienna", "PropTech & Construction SaaS"),
        ("TourRadar GmbH", "FN 339396k", "Vienna", "TravelTech & Marketplace"),
        ("mySugr GmbH", "FN 379469h", "Vienna", "HealthTech & Diabetes SaaS"),
        ("OMV AG", "FN 93363z", "Vienna", "Energy, Refining & Chemical Tech"),
        ("Erste Group Bank AG", "FN 33209m", "Vienna", "Banking & Digital Finance"),
        ("Raiffeisen Bank International AG", "FN 121017i", "Vienna", "Banking & Financial Services"),
        ("Voestalpine AG", "FN 66209t", "Linz", "High-Tech Steel & Industrial Engineering"),
        ("ANDRITZ AG", "FN 50938g", "Graz", "Plant Engineering & Technology"),
        ("STRABAG SE", "FN 88983h", "Villach", "Construction & Infrastructure"),
        ("VERBUND AG", "FN 76023z", "Vienna", "Clean Energy & Hydroelectric Utilities"),
        ("ams OSRAM AG", "FN 34109w", "Premstätten", "Sensors & Semiconductor Tech"),
        ("Palfinger AG", "FN 71706h", "Bergheim", "Hydraulic Lifting Systems & Engineering"),
        ("Mayr-Melnhof Karton AG", "FN 81906a", "Vienna", "Sustainable Packaging & Paper Tech"),
        ("Kapsch TrafficCom AG", "FN 226802h", "Vienna", "Intelligent Transportation Systems"),
        ("Rosenbauer International AG", "FN 78543x", "Leonding", "Firefighting Tech & Vehicles")
    ]

    inserted = 0
    for name, fn, city, ind in austria_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO austria_sponsors (company_name, fn_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, fn, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
