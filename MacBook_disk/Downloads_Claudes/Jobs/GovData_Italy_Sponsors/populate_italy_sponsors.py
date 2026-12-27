import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "italy_sponsored_employers.db"

def populate():
    print("=== Populating Italy Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS italy_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            partita_iva TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    italy_sponsors = [
        ("Bending Spoons S.p.A.", "P.IVA 08949040963", "Milan", "Mobile Apps & Tech Unicorn"),
        ("Satispay S.p.A.", "P.IVA 08204670969", "Milan", "Fintech & Mobile Payments"),
        ("Scalapay S.r.l.", "P.IVA 03799630124", "Milan", "Fintech & E-Commerce Payments"),
        ("Musixmatch S.p.A.", "P.IVA 10161680018", "Bologna", "MusicTech & AI Data"),
        ("STMicroelectronics S.r.l.", "P.IVA 00870460150", "Agrate Brianza", "Semiconductors & Electronics"),
        ("Leonardo S.p.A.", "P.IVA 00881841001", "Rome", "Aerospace, Defense & Security Tech"),
        ("Enel S.p.A.", "P.IVA 15844561009", "Rome", "Clean Energy & Utilities"),
        ("Eni S.p.A.", "P.IVA 00905811006", "Rome", "Energy & Green Tech Innovation"),
        ("Ferrari N.V. / S.p.A.", "P.IVA 00159560366", "Maranello", "Automotive & Engineering"),
        ("Stellantis / FCA Italy S.p.A.", "P.IVA 07973780013", "Turin", "Automotive Technology"),
        ("TIM / Telecom Italia S.p.A.", "P.IVA 00488410010", "Rome", "Telecommunications & Digital"),
        ("UniCredit S.p.A.", "P.IVA 00348170101", "Milan", "Banking & Financial Services"),
        ("Intesa Sanpaolo S.p.A.", "P.IVA 11991500015", "Turin", "Banking & Finance"),
        ("Generali Assicurazioni S.p.A.", "P.IVA 00079760328", "Trieste", "Insurance & Investment Tech"),
        ("Prysmian S.p.A.", "P.IVA 04866320965", "Milan", "Telecom Cables & Energy Systems"),
        ("Casavo Management S.r.l.", "P.IVA 09971070966", "Milan", "PropTech & Real Estate Tech"),
        ("Snam S.p.A.", "P.IVA 13271390158", "San Donato Milanese", "Energy Infrastructure & Hydrogen Tech"),
        ("Terna S.p.A.", "P.IVA 05779661007", "Rome", "Electricity Grid & Smart Grid Tech"),
        ("Amplifon S.p.A.", "P.IVA 04929160152", "Milan", "Hearing HealthCare & Tech"),
        ("Davide Campari-Milano N.V.", "P.IVA 06672120158", "Sesto San Giovanni", "Beverages & Global Consumer Goods")
    ]

    inserted = 0
    for name, piva, city, ind in italy_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO italy_sponsors (company_name, partita_iva, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, piva, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
