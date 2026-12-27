import sqlite3
import re
import os
import sys
from pathlib import Path
from datetime import datetime

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "singapore_mom_sponsors.db"

SEED_EMPLOYERS = [
    ("Sea Limited / Shopee Singapore", "Singapore", "E-commerce / Technology"),
    ("Grab Holdings Limited", "Singapore", "Superapp / Tech"),
    ("DBS Bank Ltd", "Singapore", "Banking / Financial Services"),
    ("Singapore Telecommunications Limited (Singtel)", "Singapore", "Telecommunications"),
    ("Razer Inc", "Singapore", "Gaming / Consumer Tech"),
    ("Lazada Singapore Pte Ltd", "Singapore", "E-commerce"),
    ("ByteDance / TikTok Singapore Pte Ltd", "Singapore", "Technology / Media"),
    ("Foodpanda Singapore (Delivery Hero)", "Singapore", "Food Delivery / Tech"),
    ("Standard Chartered Bank (Singapore) Limited", "Singapore", "Banking"),
    ("CapitaLand Investment Limited", "Singapore", "Real Estate / Investments"),
    ("Dyson Operations Pte Ltd", "Singapore", "Consumer Tech / Engineering"),
    ("Agoda Services Pte Ltd", "Singapore", "Travel Tech"),
    ("Flexport International LLC (Singapore Branch)", "Singapore", "Logistics Tech"),
    ("Stripe Payments Singapore Pte Ltd", "Singapore", "Fintech"),
    ("Workato Pte Ltd", "Singapore", "Enterprise Automation"),
    ("Ninja Van (Ninja Logistics Pte Ltd)", "Singapore", "Logistics / Supply Chain"),
    ("Carousell Pte Ltd", "Singapore", "E-commerce"),
    ("Secretlab SG Pte Ltd", "Singapore", "Consumer Tech"),
    ("Sheng Siong Group Ltd", "Singapore", "Retail / FMCG"),
    ("OCBC Bank (Oversea-Chinese Banking Corp)", "Singapore", "Banking"),
    ("United Overseas Bank Limited (UOB)", "Singapore", "Banking"),
    ("Keppel Corporation Limited", "Singapore", "Infrastructure / Energy"),
    ("Sembcorp Industries Ltd", "Singapore", "Energy / Urban Solutions"),
    ("Wilmar International Limited", "Singapore", "Agribusiness"),
    ("Flex (Flextronics International Singapore)", "Singapore", "Electronics Manufacturing")
]

def init_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS singapore_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            location TEXT,
            sector TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP
        )
    """)
    conn.commit()

def populate_database():
    print("=== Singapore MOM EP & Foreign Pass Sponsors Importer ===")
    print(f"Database Path: {DB_PATH}")
    
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for name, loc, sec in SEED_EMPLOYERS:
        try:
            cursor.execute("""
                INSERT OR IGNORE INTO singapore_sponsors (company_name, location, sector)
                VALUES (?, ?, ?)
            """, (name, loc, sec))
            if cursor.rowcount > 0:
                inserted += 1
            else:
                skipped += 1
        except Exception:
            pass

    conn.commit()
    conn.close()

    print(f"[Done] Total Inserted: {inserted} | Skipped/Duplicates: {skipped}")

if __name__ == "__main__":
    populate_database()
