import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "poland_work_permit_employers.db"

def populate():
    print("=== Populating Poland Work Permits Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS poland_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            nip_krs TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    poland_sponsors = [
        ("Asseco Poland S.A.", "NIP 5220003782", "Rzeszów", "IT & Software"),
        ("Comarch S.A.", "NIP 6770065406", "Kraków", "IT & Software"),
        ("CD Projekt S.A.", "NIP 7342867148", "Warsaw", "Gaming & Entertainment"),
        ("Allegro.eu S.A.", "NIP 5252674798", "Poznań", "E-Commerce & Tech"),
        ("InPost S.A.", "NIP 6793087624", "Kraków", "Logistics & Tech"),
        ("PKN Orlen S.A.", "NIP 7740001454", "Płock", "Energy & Petrochemicals"),
        ("PKO Bank Polski S.A.", "NIP 5250007738", "Warsaw", "Banking & Finance"),
        ("Bank Pekao S.A.", "NIP 5260006840", "Warsaw", "Banking & Finance"),
        ("PZU S.A.", "NIP 5260251049", "Warsaw", "Insurance & Finance"),
        ("LPP S.A.", "NIP 5831014892", "Gdańsk", "Retail & E-Commerce"),
        ("Dino Polska S.A.", "NIP 6972141549", "Krotoszyn", "Retail & Supermarkets"),
        ("Techland S.A.", "NIP 8960005694", "Wrocław", "Gaming & Tech"),
        ("Nokia Solutions and Networks Sp. z o.o.", "NIP 5272428588", "Wrocław", "Telecommunications"),
        ("Motorola Solutions Systems Poland", "NIP 6772097960", "Kraków", "Software & Hardware"),
        ("Capgemini Polska Sp. z o.o.", "NIP 5262707248", "Kraków", "IT Services & Business Services"),
        ("Luxoft Poland Sp. z o.o.", "NIP 5252481600", "Wrocław", "Software Engineering"),
        ("EPAM Systems Poland Sp. z o.o.", "NIP 5272658826", "Kraków", "Software Engineering"),
        ("Sii Polska Sp. z o.o.", "NIP 5252352907", "Warsaw", "IT Consulting & Software"),
        ("Netguru Sp. z o.o.", "NIP 7781454968", "Poznań", "Software & Product Design"),
        ("Ten Square Games S.A.", "NIP 8971772535", "Wrocław", "Gaming & Mobile")
    ]

    inserted = 0
    for name, nip, city, ind in poland_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO poland_sponsors (company_name, nip_krs, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, nip, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
