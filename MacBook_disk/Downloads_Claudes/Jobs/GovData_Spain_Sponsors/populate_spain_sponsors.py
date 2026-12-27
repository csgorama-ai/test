import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "spain_sponsored_employers.db"

def populate():
    print("=== Populating Spain Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS spain_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            cif_nif TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    spain_sponsors = [
        ("Indra Sistemas S.A.", "CIF A28599033", "Madrid", "IT Consulting & Defense Tech"),
        ("Telefónica S.A.", "CIF A28015865", "Madrid", "Telecommunications & Tech"),
        ("Amadeus IT Group S.A.", "CIF A84213858", "Madrid", "Travel Tech & SaaS"),
        ("GlovoApp Development S.L.", "CIF B66366923", "Barcelona", "On-Demand Delivery & Tech"),
        ("Factorial / Summary Software S.L.", "CIF B66847112", "Barcelona", "HR Software & Fintech"),
        ("Wallbox Telecom S.A.", "CIF A66542028", "Barcelona", "EV Charging & CleanTech"),
        ("Cabify / Maxi Mobility Spain S.L.", "CIF B86266012", "Madrid", "Mobility Tech"),
        ("Flywire Payment Technologies S.L.", "CIF B98363724", "Valencia", "Fintech & Global Payments"),
        ("Typeform SL", "CIF B65824674", "Barcelona", "Software & Survey SaaS"),
        ("RavenPack International S.L.", "CIF B92437615", "Marbella", "Financial Big Data & AI"),
        ("BBVA S.A.", "CIF A48265169", "Bilbao", "Banking & Fintech"),
        ("Banco Santander S.A.", "CIF A39000013", "Santander", "Banking & Global Finance"),
        ("Repsol S.A.", "CIF A78252131", "Madrid", "Energy & Clean Energy Tech"),
        ("Iberdrola S.A.", "CIF A48012041", "Bilbao", "Renewable Energy & Utilities"),
        ("Jobandtalent / Jobandtalent Spain S.L.", "CIF B85686004", "Madrid", "HR Tech & Workforce Marketplace"),
        ("Paack Logistics SL", "CIF B66579624", "Barcelona", "Logistics Tech"),
        ("Idealista S.A.", "CIF A82860478", "Madrid", "PropTech & Marketplace"),
        ("TravelPerk S.L.", "CIF B66484551", "Barcelona", "Corporate Travel SaaS"),
        ("Clikalia España S.L.", "CIF B88045620", "Madrid", "PropTech & Real Estate Tech"),
        ("Capchase Spain S.L.", "CIF B01947233", "Madrid", "Fintech & Non-Dilutive Capital")
    ]

    inserted = 0
    for name, cif, city, ind in spain_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO spain_sponsors (company_name, cif_nif, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, cif, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
