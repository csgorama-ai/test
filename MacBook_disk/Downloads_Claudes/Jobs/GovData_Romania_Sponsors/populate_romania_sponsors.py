import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "romania_sponsored_employers.db"

def populate():
    print("=== Populating Romania Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS romania_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            cui_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    romania_sponsors = [
        ("UiPath SRL", "CUI 18170582", "Bucharest", "Enterprise RPA & AI Software Unicorn"),
        ("Bitdefender SRL", "CUI 14189083", "Bucharest", "Cybersecurity & Antivirus Tech"),
        ("eMAG / Dante International SA", "CUI 14399840", "Bucharest", "E-Commerce & Tech Platform"),
        ("Banca Transilvania SA", "CUI 5022670", "Cluj-Napoca", "Banking & Digital Finance"),
        ("OMV Petrom SA", "CUI 1590120", "Bucharest", "Energy & Refining Innovation"),
        ("Automobile Dacia SA", "CUI 160796", "Mioveni", "Automotive & Engineering"),
        ("Endava Romania SRL", "CUI 13575910", "Cluj-Napoca", "Software Engineering Services"),
        ("Luxoft Professional Romania SRL", "CUI 24653550", "Bucharest", "Software Tech & Engineering"),
        ("Cognizant Softvision SRL", "CUI 11333796", "Cluj-Napoca", "Software Development Services"),
        ("Zitec COM SRL", "CUI 15495579", "Bucharest", "Software & Cloud Services"),
        ("FintechOS SRL", "CUI 37703080", "Bucharest", "Fintech Financial Infrastructure Software"),
        ("CyberGhost SRL", "CUI 28945642", "Bucharest", "Cybersecurity & Privacy VPN Tech"),
        ("Superbet Interactive Romania SRL", "CUI 34774502", "Bucharest", "Tech & Entertainment Software"),
        ("Fortech SRL", "CUI 16016252", "Cluj-Napoca", "Software Outsourcing Services"),
        ("Tremend Software Consulting SRL", "CUI 17855325", "Bucharest", "Software Consultancy & Engineering"),
        ("Cegeka Romania SRL", "CUI 16408226", "Bucharest", "IT Services & Multicloud Solutions"),
        ("TotalSoft SA", "CUI 6428751", "Bucharest", "Enterprise ERP Software"),
        ("Fitbit Romania / Vector Watch SRL", "CUI 34279090", "Bucharest", "Wearables & IoT HealthTech"),
        ("Softbinator Technologies SA", "CUI 30349887", "Bucharest", "Software Engineering Services"),
        ("Finastra Romania SRL", "CUI 18882062", "Bucharest", "Financial Software Solutions")
    ]

    inserted = 0
    for name, cui, city, ind in romania_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO romania_sponsors (company_name, cui_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, cui, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
