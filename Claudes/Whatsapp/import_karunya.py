import os
import csv
import sqlite3
import re
from datetime import datetime

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "karunya_tracker.db")
CSV_FILE = r"F:\Downloads\Telegram Desktop\karunya_contacts.csv"

def clean_phone(phone):
    """Clean phone number to remove + and spaces."""
    if not phone:
        return ""
    return re.sub(r'\D', '', phone)

def import_contacts():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        count = 0
        for row in reader:
            name = row.get("person_name", "").strip()
            phone = row.get("phone", "").strip()
            
            if not name or not phone:
                continue
                
            mobile_formatted = clean_phone(phone)
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            try:
                cursor.execute("""
                    INSERT OR IGNORE INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status)
                    VALUES (?, ?, ?, ?, ?, 'pending')
                """, (timestamp, name, name, phone, mobile_formatted))
                if cursor.rowcount > 0:
                    count += 1
            except Exception as e:
                print(f"Error inserting {name}: {e}")
                
    conn.commit()
    conn.close()
    print(f"Successfully imported {count} new contacts from Karunya CSV.")

if __name__ == "__main__":
    import_contacts()
