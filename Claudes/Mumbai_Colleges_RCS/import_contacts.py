import os
import re
import csv
import json
import sqlite3
from datetime import datetime

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(PROJECT_DIR, "mumbai_colleges_tracker.db")
CSV_FILE = os.path.join(PROJECT_DIR, "contacts.csv")
SMS_CONFIG_FILE = os.path.join(PROJECT_DIR, "sms_config.json")

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            username TEXT,
            name TEXT,
            mobile_raw TEXT,
            mobile_formatted TEXT UNIQUE,
            status TEXT DEFAULT 'pending',
            sent_time TEXT,
            error_message TEXT,
            sr_no TEXT,
            college_name TEXT,
            remarks TEXT,
            is_landline INTEGER DEFAULT 0,
            is_test INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def clean_phone(phone_str):
    """Sanitizes and formats phone numbers to 91XXXXXXXXXX (landlines keep their STD code)."""
    if not phone_str:
        return None
    digits = re.sub(r'\D', '', str(phone_str))
    if digits.startswith('0'):
        digits = digits[1:]

    if len(digits) == 10:
        return '91' + digits
    elif len(digits) == 12 and digits.startswith('91'):
        return digits

    return None

def is_landline(formatted):
    """Indian mobile numbers start with 6-9; anything else (e.g. 22 for Mumbai) is a landline."""
    return formatted[2] not in "6789"

def import_contacts():
    init_db()

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    inserted = 0
    landlines = 0
    duplicates = 0
    invalid = 0

    with open(CSV_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sr_no = row.get("sr_no", "").strip()
            college = row.get("college_name", "").strip()
            phone = row.get("phone", "").strip()
            remarks = row.get("remarks", "").strip()

            formatted = clean_phone(phone)
            if not college or not formatted:
                print(f"  [Invalid] Skipped: {college} ({phone})")
                invalid += 1
                continue

            landline = 1 if is_landline(formatted) else 0

            cursor.execute("""
                INSERT OR IGNORE INTO candidates
                    (timestamp, username, name, mobile_raw, mobile_formatted, status,
                     sr_no, college_name, remarks, is_landline, is_test)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, 0)
            """, (timestamp, college, college, phone, formatted, sr_no, college, remarks, landline))

            if cursor.rowcount > 0:
                inserted += 1
                landlines += landline
                tag = "LANDLINE" if landline else "MOBILE"
                print(f"  [Inserted] {college:<20} {formatted}  [{tag}]")
            else:
                duplicates += 1

    # Test numbers from sms_config.json — used only in Test mode, never in a live campaign
    with open(SMS_CONFIG_FILE, "r", encoding="utf-8") as f:
        test_numbers = json.load(f).get("test_numbers", [])

    for t in test_numbers:
        formatted = clean_phone(t["number"])
        cursor.execute("""
            INSERT OR IGNORE INTO candidates
                (timestamp, username, name, mobile_raw, mobile_formatted, status,
                 sr_no, college_name, remarks, is_landline, is_test)
            VALUES (?, ?, ?, ?, ?, 'pending', NULL, NULL, 'Test number', 0, 1)
        """, (timestamp, t["name"], t["name"], t["number"], formatted))
        if cursor.rowcount > 0:
            print(f"  [Inserted] {t['name']:<20} {formatted}  [TEST]")

    conn.commit()
    conn.close()

    print(f"\nImport Summary:")
    print(f"- Inserted: {inserted} (of which landlines: {landlines})")
    print(f"- Duplicates skipped: {duplicates}")
    print(f"- Invalid format skipped: {invalid}")

if __name__ == "__main__":
    import_contacts()
