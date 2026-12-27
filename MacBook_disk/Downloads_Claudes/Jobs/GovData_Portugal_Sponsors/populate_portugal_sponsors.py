import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "portugal_sponsored_employers.db"

def populate():
    print("=== Populating Portugal Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS portugal_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            nif_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    portugal_sponsors = [
        ("OutSystems - Software Em Rede S.A.", "NIF 505187768", "Lisbon", "Low-Code Enterprise Software"),
        ("Talkdesk Portugal Unipessoal Lda", "NIF 510408544", "Lisbon", "Cloud Contact Center SaaS"),
        ("Feedzai - Consultoria E Inovação Tecnológica S.A.", "NIF 508825838", "Coimbra", "Fintech AI & Fraud Prevention"),
        ("Critical TechWorks S.A.", "NIF 514930334", "Porto", "Automotive Software Engineering"),
        ("Critical Software S.A.", "NIF 504285812", "Coimbra", "Critical Systems Software"),
        ("Unbabel Portugal Lda", "NIF 510793618", "Lisbon", "AI Translation Tech"),
        ("Farfetch Portugal Unipessoal Lda", "NIF 508785089", "Porto", "Luxury E-Commerce Tech"),
        ("EDP - Energias de Portugal S.A.", "NIF 500697256", "Lisbon", "Renewables & Clean Energy"),
        ("Galp Energia SGPS S.A.", "NIF 504499774", "Lisbon", "Energy & Innovation"),
        ("Millennium BCP S.A.", "NIF 501525882", "Lisbon", "Banking & Financial Services"),
        ("Novabase S.G.P.S. S.A.", "NIF 502280182", "Lisbon", "IT Services & Financial Solutions"),
        ("Codedlines / SWORD Health Portugal Lda", "NIF 513470763", "Porto", "HealthTech & Virtual Care"),
        ("Anchorage Digital Portugal Unipessoal Lda", "NIF 515286463", "Porto", "Fintech & Crypto Infrastructure"),
        ("Veniam / Sonatus Portugal Lda", "NIF 510373856", "Porto", "Connected Vehicle Mesh Networking"),
        ("Defined.ai / DefinedData Unipessoal Lda", "NIF 513689404", "Lisbon", "AI Training Data & NLP"),
        ("Infraspeak S.A.", "NIF 513490713", "Porto", "Facility Management SaaS"),
        ("Prodsmart / Autodesk Portugal Lda", "NIF 510332823", "Lisbon", "Manufacturing Execution Software"),
        ("Remote Portugal Unipessoal Lda", "NIF 515764020", "Lisbon", "HR Tech & Global Employment"),
        ("Bizay / 360imprimir S.A.", "NIF 510803737", "Lisbon", "Tech & E-Commerce Logistics"),
        ("SentinelOne Portugal Unipessoal Lda", "NIF 516315809", "Porto", "Cybersecurity & Autonomous AI")
    ]

    inserted = 0
    for name, nif, city, ind in portugal_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO portugal_sponsors (company_name, nif_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, nif, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
