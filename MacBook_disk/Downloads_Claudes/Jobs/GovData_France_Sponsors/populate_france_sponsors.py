import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "france_sponsored_employers.db"

def populate():
    print("=== Populating France Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS france_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            siren_siret TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    france_sponsors = [
        ("Doctolib SAS", "SIREN 794598813", "Paris", "HealthTech & Telehealth Software"),
        ("Mistral AI SAS", "SIREN 952418309", "Paris", "Generative AI & LLM Tech"),
        ("Qonto / Olinda SAS", "SIREN 819489626", "Paris", "Fintech & Neobanking"),
        ("Mirakl SAS", "SIREN 533383071", "Paris", "E-Commerce & Marketplace SaaS"),
        ("Contentsquare SAS", "SIREN 752952549", "Paris", "Digital Experience Analytics SaaS"),
        ("Back Market / Jungmoto SAS", "SIREN 807466354", "Paris", "Refurbished Tech & E-Commerce"),
        ("Ledger SAS", "SIREN 529991135", "Paris", "Crypto Hardware & Web3 Security"),
        ("Payfit SAS", "SIREN 810729376", "Paris", "Payroll & HR Automation SaaS"),
        ("Dataiku SAS", "SIREN 792226292", "Paris", "Enterprise AI & Data Science Platform"),
        ("Alan SA", "SIREN 818370744", "Paris", "Health Insurance & Digital Health Tech"),
        ("Sorare SAS", "SIREN 844881730", "Paris", "Web3 Gaming & Sports Tech"),
        ("Exotec SAS", "SIREN 812822476", "Croix", "Robotics & Warehouse Automation"),
        ("Dassault Systèmes SE", "SIREN 322306440", "Vélizy-Villacoublay", "3D Design & PLM Software"),
        ("Capgemini SE", "SIREN 330703844", "Paris", "IT Services & Cloud Consulting"),
        ("Schneider Electric SE", "SIREN 542048574", "Rueil-Malmaison", "Energy Management & Automation"),
        ("TotalEnergies SE", "SIREN 542051180", "Courbevoie", "Energy & Clean Transition Tech"),
        ("L'Oréal SA", "SIREN 632012100", "Clichy", "BeautyTech & Global Consumer Goods"),
        ("Airbus SE (France)", "SIREN 383474814", "Toulouse", "Aerospace & Avionics Engineering"),
        ("Sanofi SA", "SIREN 395030890", "Paris", "Biopharmaceuticals & Healthcare"),
        ("BNP Paribas SA", "SIREN 662042449", "Paris", "Banking & Global Financial Services")
    ]

    inserted = 0
    for name, siren, city, ind in france_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO france_sponsors (company_name, siren_siret, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, siren, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
