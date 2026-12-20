import os
import re
import csv
import sqlite3
from collections import defaultdict
from datetime import datetime

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(PROJECT_DIR, "mumbai_colleges_tracker.db")
CSV_FILE = os.path.join(PROJECT_DIR, "india_college_phones_all_2026-10-15.csv")
SOURCE_TAG = "india_college_phones_all_2026-10-15"  # Stored in candidates.source; the RCS campaign targets this tag

IMPORT_LIMIT = 100   # Number of colleges to add per import run (one mobile number per college)
STATES = []          # e.g. ["Maharashtra", "Karnataka"]; empty = all states

# Numbers published as WhatsApp / click-to-call links are the most likely to be monitored mobiles
SOURCE_RANK = {"whatsapp_link": 0, "tel_link": 1, "text": 2}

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
            is_test INTEGER DEFAULT 0,
            source TEXT
        )
    """)
    try:
        cursor.execute("ALTER TABLE candidates ADD COLUMN source TEXT")
    except Exception:
        pass
    conn.commit()
    conn.close()

def clean_phone(phone_str):
    """Sanitizes and formats phone numbers to 91XXXXXXXXXX."""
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
    """Indian mobile numbers start with 6-9; anything else is a landline."""
    return formatted[2] not in "6789"

def import_india_colleges():
    init_db()

    with open(CSV_FILE, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    # Only phone_type = mobile is used; landline and toll_free rows are ignored
    mobiles = [r for r in rows if r.get("phone_type", "").strip() == "mobile"]
    ignored = len(rows) - len(mobiles)

    # A number listed for more than one college is usually a website vendor or call centre — skip it
    colleges_per_phone = defaultdict(set)
    for r in mobiles:
        colleges_per_phone[r["phone"]].add(r["aishe_code"])

    # Best mobile per college (WhatsApp link > tel link > plain text)
    best = {}
    shared = 0
    for r in mobiles:
        if STATES and r["state"] not in STATES:
            continue
        if len(colleges_per_phone[r["phone"]]) > 1:
            shared += 1
            continue
        rank = SOURCE_RANK.get(r["source"], 9)
        current = best.get(r["aishe_code"])
        if current is None or rank < SOURCE_RANK.get(current["source"], 9):
            best[r["aishe_code"]] = r

    # Round-robin across states so the batch isn't concentrated in one region
    by_state = defaultdict(list)
    for r in sorted(best.values(), key=lambda r: SOURCE_RANK.get(r["source"], 9)):
        by_state[r["state"]].append(r)
    ordered = []
    while any(by_state.values()):
        for state in sorted(by_state):
            if by_state[state]:
                ordered.append(by_state[state].pop(0))

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    inserted = 0
    duplicates = 0
    invalid = 0

    for r in ordered:
        if inserted >= IMPORT_LIMIT:
            break

        college = r["college_name"].strip()
        phone = r["phone"].strip()
        formatted = clean_phone(phone)
        if not college or not formatted or is_landline(formatted):
            invalid += 1
            continue

        cursor.execute("""
            INSERT OR IGNORE INTO candidates
                (timestamp, username, name, mobile_raw, mobile_formatted, status,
                 sr_no, college_name, remarks, is_landline, is_test, source)
            VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?, 0, 0, ?)
        """, (timestamp, college, college, r["phone_as_written"], formatted,
              r["aishe_code"], college, f"{r['district']}, {r['state']} ({r['source']})", SOURCE_TAG))

        if cursor.rowcount > 0:
            inserted += 1
            print(f"  [Inserted] {college[:45]:<45} {formatted}  [{r['state']}]")
        else:
            duplicates += 1

    conn.commit()
    conn.close()

    print(f"\nImport Summary:")
    print(f"- Inserted: {inserted} (limit {IMPORT_LIMIT})")
    print(f"- Landline/toll-free rows ignored: {ignored}")
    print(f"- Mobile rows skipped (number shared by multiple colleges): {shared}")
    print(f"- Duplicates skipped (already in DB): {duplicates}")
    print(f"- Invalid format skipped: {invalid}")

if __name__ == "__main__":
    import_india_colleges()
