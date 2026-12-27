import sqlite3
import re
import os
import sys
from pathlib import Path
import urllib.request
from datetime import datetime

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "ireland_dete_sponsors.db"

SEED_EMPLOYERS = [
    ("Google Ireland Limited", "Dublin", "Technology"),
    ("Meta Platforms Ireland Limited", "Dublin", "Technology"),
    ("Accenture Ireland", "Dublin", "Professional Services"),
    ("Stripe Technology Europe Limited", "Dublin", "Fintech / Technology"),
    ("Pfizer Ireland Pharmaceuticals", "Cork / Dublin", "Pharmaceuticals"),
    ("TikTok Technology Limited", "Dublin", "Technology"),
    ("Microsoft Ireland Operations Limited", "Dublin", "Technology"),
    ("Amazon Data Services Ireland Limited", "Dublin", "Cloud / Technology"),
    ("Workday Limited", "Dublin", "SaaS / Technology"),
    ("HubSpot Ireland Limited", "Dublin", "Software"),
    ("Salesforce.com Enterprise Limited", "Dublin", "CRM / Cloud"),
    ("IBM Ireland Product Distribution Limited", "Dublin", "Technology"),
    ("Intel Ireland Limited", "Kildare", "Semiconductors / Hardware"),
    ("Apple Distribution International Limited", "Cork", "Consumer Electronics"),
    ("LinkedIn Ireland Unlimited Company", "Dublin", "Social Media / Tech"),
    ("SAP Shared Services Ireland Limited", "Galway / Dublin", "Enterprise Software"),
    ("Oracle Corporation Ireland Limited", "Dublin", "Database / Cloud"),
    ("PayPal SE (Ireland Branch)", "Dublin / Louth", "Financial Services"),
    ("eBay European Operations Limited", "Dublin", "E-commerce"),
    ("AirBnB Ireland Unlimited Company", "Dublin", "Travel Tech"),
    ("Ericsson Ireland Limited", "Athlone / Dublin", "Telecommunications"),
    ("DocuSign International Unlimited Company", "Dublin", "Software"),
    ("Qualtrics International Limited", "Dublin", "Experience Management"),
    ("Zendesk International Limited", "Dublin", "Customer Service Tech"),
    ("Slack Technologies Limited", "Dublin", "Communication Tech")
]

def init_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ireland_sponsors (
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
    print("=== Ireland DETE Employment Permit Sponsors Importer ===")
    print(f"Database Path: {DB_PATH}")
    
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for name, loc, sec in SEED_EMPLOYERS:
        try:
            cursor.execute("""
                INSERT OR IGNORE INTO ireland_sponsors (company_name, location, sector)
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
