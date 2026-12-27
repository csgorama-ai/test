import sqlite3
import re
import os
import sys
from pathlib import Path
from bs4 import BeautifulSoup
import urllib.request

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "netherlands_ind_sponsors.db"
SOURCE_URL = "https://ind.nl/en/public-register-recognised-sponsors/public-register-work"
LOCAL_STEP_PATH = Path(r"C:\Users\HP\.gemini\antigravity\brain\6e0d9a34-6d64-4e08-bc26-74b5da118648\.system_generated\steps\885\content.md")

def init_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS netherlands_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            kvk_number TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP
        )
    """)
    conn.commit()

def populate_database():
    print("=== Netherlands IND Recognised Sponsors Importer ===")
    print(f"Database Path: {DB_PATH}")
    
    html_content = ""
    if LOCAL_STEP_PATH.exists():
        print(f"Reading cached content from {LOCAL_STEP_PATH}...")
        with open(LOCAL_STEP_PATH, "r", encoding="utf-8") as f:
            html_content = f.read()
    else:
        print(f"Fetching live content from {SOURCE_URL}...")
        req = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req) as resp:
            html_content = resp.read().decode("utf-8")

    soup = BeautifulSoup(html_content, "html.parser")
    table = soup.find("table")
    if not table:
        print("[Error] Could not locate table in HTML content.")
        return

    rows = table.find_all("tr")
    print(f"Found {len(rows)} table rows...")

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for r in rows:
        th = r.find("th")
        td = r.find("td")
        if not th or not td:
            continue
        
        name = th.get_text(strip=True)
        kvk = td.get_text(strip=True)

        if not name or name == "Organisation":
            continue

        try:
            cursor.execute("""
                INSERT OR IGNORE INTO netherlands_sponsors (company_name, kvk_number)
                VALUES (?, ?)
            """, (name, kvk))
            if cursor.rowcount > 0:
                inserted += 1
            else:
                skipped += 1
        except Exception as e:
            pass

    conn.commit()
    conn.close()

    print(f"[Done] Total Inserted: {inserted} | Skipped/Duplicates: {skipped}")

if __name__ == "__main__":
    populate_database()
