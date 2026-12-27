import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "belgium_sponsored_employers.db"

def populate():
    print("=== Populating Belgium Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS belgium_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            kbo_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    belgium_sponsors = [
        ("IMEC VZW", "BE 0425.290.662", "Leuven", "Nanoelectronics & Semiconductor Research"),
        ("UCB SA", "BE 0403.053.608", "Brussels", "Biopharmaceuticals"),
        ("Barco NV", "BE 0473.191.041", "Kortrijk", "Display & Digital Health Technology"),
        ("Colruyt Group", "BE 0400.378.485", "Halle", "Retail & Tech Logistics"),
        ("Proximus NV", "BE 0202.239.951", "Brussels", "Telecommunications & Digital"),
        ("KBC Group NV", "BE 0403.227.515", "Brussels", "Banking & Financial Services"),
        ("Belfius Bank SA", "BE 0403.201.185", "Brussels", "Financial Services"),
        ("Solvay SA", "BE 0403.091.220", "Brussels", "Advanced Materials & Chemicals"),
        ("Odoo SA", "BE 0477.472.701", "Grand-Rosière", "Enterprise ERP Software"),
        ("Showpad NV", "BE 0838.835.474", "Ghent", "Sales Enablement Software"),
        ("Deliverect NV", "BE 0699.969.577", "Ghent", "SaaS & FoodTech"),
        ("Collibra NV", "BE 0808.067.271", "Brussels", "Data Governance & Software"),
        ("Teamleader NV", "BE 0847.458.784", "Ghent", "SaaS & Business Software"),
        ("Lucideus / Complycube", "BE 0741.879.351", "Brussels", "Fintech & RegTech"),
        ("Agfa-Gevaert NV", "BE 0404.021.704", "Mortsel", "Healthcare IT & Imaging"),
        ("Euroclear SA", "BE 0426.241.979", "Brussels", "Financial Market Infrastructure"),
        ("Materialise NV", "BE 0441.131.254", "Leuven", "3D Printing & Software"),
        ("EVS Broadcast Equipment SA", "BE 0452.080.178", "Liège", "Broadcast Technology & Video"),
        ("Melexis NV", "BE 0435.604.729", "Ieper", "Microelectronic Semiconductors"),
        ("Sofina SA", "BE 0403.219.397", "Brussels", "Holding & Investment Tech")
    ]

    inserted = 0
    for name, kbo, city, ind in belgium_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO belgium_sponsors (company_name, kbo_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, kbo, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
