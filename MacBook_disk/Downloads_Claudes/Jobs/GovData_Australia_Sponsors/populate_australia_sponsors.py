import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "australia_sponsored_employers.db"

def populate():
    print("=== Populating Australia Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS australia_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            abn_acn TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    australia_sponsors = [
        ("Atlassian Corporation", "ABN 53 102 443 916", "Sydney", "Software & Cloud"),
        ("Canva Pty Ltd", "ABN 80 158 929 938", "Sydney", "Design & Tech"),
        ("Macquarie Group Limited", "ABN 94 122 169 279", "Sydney", "Financial Services"),
        ("Commonwealth Bank of Australia", "ABN 48 123 123 124", "Sydney", "Banking"),
        ("BHP Group Limited", "ABN 49 004 028 077", "Melbourne", "Mining & Resources"),
        ("Rio Tinto Limited", "ABN 96 004 458 404", "Melbourne", "Mining & Resources"),
        ("Codelify / Technology One", "ABN 61 010 487 171", "Brisbane", "Software"),
        ("Xero Australia Pty Ltd", "ABN 80 127 012 721", "Melbourne", "Accounting Software"),
        ("SafetyCulture Pty Ltd", "ABN 34 136 781 058", "Sydney", "Operations Software"),
        ("Culture Amp Pty Ltd", "ABN 91 146 648 407", "Melbourne", "HR Tech"),
        ("Employment Hero Pty Ltd", "ABN 71 160 030 500", "Sydney", "HR Tech & Payroll"),
        ("WiseTech Global Limited", "ABN 41 065 894 433", "Sydney", "Logistics Software"),
        ("Afterpay / Block Australia", "ABN 61 628 282 344", "Melbourne", "Fintech"),
        ("Airwallex Pty Ltd", "ABN 37 609 653 312", "Melbourne", "Fintech & Payments"),
        ("ResMed Limited", "ABN 46 003 765 913", "Sydney", "Healthcare & Medical Tech"),
        ("Telstra Corporation Limited", "ABN 33 051 775 556", "Melbourne", "Telecommunications"),
        ("REA Group Limited", "ABN 54 068 349 066", "Melbourne", "PropTech & Media"),
        ("Seek Limited", "ABN 46 080 075 314", "Melbourne", "HR Tech & Online Marketplace"),
        ("Zip Co Limited", "ABN 50 164 440 999", "Sydney", "Fintech"),
        ("Optus Administration Pty Ltd", "ABN 79 055 179 472", "Sydney", "Telecommunications")
    ]

    inserted = 0
    for name, abn, city, ind in australia_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO australia_sponsors (company_name, abn_acn, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, abn, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
