import sqlite3
import re
import os
import sys
from pathlib import Path
from bs4 import BeautifulSoup
import urllib.request

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Denmark_SIRI/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "denmark_siri_certified.db"
SOURCE_URL = "https://nyidanmark.dk/en-GB/Words-and-concepts/SIRI/Certified-companies"
RAW_HTML_PATH = DATA_DIR / "siri_certified_companies.html"

def init_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS denmark_siri_companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            cvr_number TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP,
            careers_url TEXT
        )
    """)
    conn.commit()

def populate_database():
    print("=== Denmark SIRI Fast-Track Certified Companies Importer ===")
    print(f"Database Path: {DB_PATH}")

    print(f"Fetching live content from {SOURCE_URL}...")
    req = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        html_content = resp.read().decode("utf-8")

    with open(RAW_HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"Saved raw page to {RAW_HTML_PATH}")

    soup = BeautifulSoup(html_content, "html.parser")
    table = soup.find("table")
    if not table:
        print("[Error] Could not locate table in HTML content.")
        return

    updated = re.search(r"Last updated\s+([0-9]{2}-[0-9]{2}-[0-9]{4})", soup.get_text(" "))
    if updated:
        print(f"SIRI list last updated: {updated.group(1)}")

    rows = table.find_all("tr")
    print(f"Found {len(rows)} table rows...")

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for r in rows:
        cells = r.find_all(["td", "th"])
        if len(cells) < 2:
            continue

        name = " ".join(cells[0].get_text(" ", strip=True).split())
        cvr = re.sub(r"\D", "", cells[1].get_text(strip=True))

        if not name or name == "Name of company":
            continue

        try:
            cursor.execute("""
                INSERT OR IGNORE INTO denmark_siri_companies (company_name, cvr_number)
                VALUES (?, ?)
            """, (name, cvr or None))
            if cursor.rowcount > 0:
                inserted += 1
            else:
                skipped += 1
        except Exception as e:
            pass

    conn.commit()
    total = cursor.execute("SELECT COUNT(*) FROM denmark_siri_companies").fetchone()[0]
    conn.close()

    print(f"[Done] Total Inserted: {inserted} | Skipped/Duplicates: {skipped} | In DB: {total}")

if __name__ == "__main__":
    populate_database()
