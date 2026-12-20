import os
import re
import sqlite3
import pandas as pd

DB_FILE = r"/Users/sandeepjain/Downloads/Claudes/Whatsapp/iic_whatsapp_tracker.db"
CSV_FILE = r"/Users/sandeepjain/Downloads/Claudes/CollegeFaculty/CollegeFaculty/whatsapp_phone_numbers_with_91.csv"
TXT_FILE = r"/Users/sandeepjain/Downloads/Claudes/CollegeFaculty/CollegeFaculty/whatsapp_numbers.txt"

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
            error_message TEXT
        )
    """)
    conn.commit()
    conn.close()

def clean_phone(phone_str):
    if not phone_str or pd.isna(phone_str):
        return None
    phone_str = str(phone_str).strip()
    if phone_str.endswith('.0'):
        phone_str = phone_str[:-2]
    digits = re.sub(r'\D', '', phone_str)
    if digits.startswith('0'):
        digits = digits[1:]
    
    if len(digits) == 10:
        return '91' + digits
    elif len(digits) == 12 and digits.startswith('91'):
        return digits
    elif len(digits) > 10 and digits.startswith('91'):
        return digits[:12]
        
    return None

def main():
    init_db()
    
    numbers_raw = []
    
    if os.path.exists(CSV_FILE):
        df = pd.read_csv(CSV_FILE)
        if 'Phone' in df.columns:
            numbers_raw.extend(df['Phone'].tolist())
        else:
            print("CSV does not have 'Phone' column")
    else:
        print(f"CSV not found: {CSV_FILE}")
        
    if os.path.exists(TXT_FILE):
        with open(TXT_FILE, 'r') as f:
            for line in f:
                if line.strip():
                    numbers_raw.append(line.strip())
    else:
        print(f"TXT not found: {TXT_FILE}")
        
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    inserted = 0
    duplicates = 0
    invalid = 0
    
    unique_formatted = set()
    
    for raw in numbers_raw:
        formatted = clean_phone(raw)
        if not formatted:
            invalid += 1
            continue
            
        if formatted in unique_formatted:
            duplicates += 1
            continue
            
        unique_formatted.add(formatted)
        
        try:
            cursor.execute("""
                INSERT INTO candidates (name, mobile_raw, mobile_formatted, status)
                VALUES (?, ?, ?, 'pending')
            """, (f"Candidate_{len(unique_formatted)}", str(raw), formatted))
            inserted += 1
        except sqlite3.IntegrityError:
            duplicates += 1
            
    conn.commit()
    conn.close()
    
    print(f"Import Summary:")
    print(f"- Total raw lines read: {len(numbers_raw)}")
    print(f"- Successfully inserted unique valid numbers: {inserted}")
    print(f"- Duplicates skipped: {duplicates}")
    print(f"- Invalid format skipped: {invalid}")

if __name__ == '__main__':
    main()
