import csv
import sqlite3
import datetime
from pathlib import Path

tsv_path = Path(r"/Users/sandeepjain/Downloads/Claudes/table.tsv")
db_path = Path(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db")

if not tsv_path.exists():
    print(f"TSV file not found: {tsv_path}")
    exit(1)

if not db_path.exists():
    print(f"Database not found: {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

inserted_colleges = 0
inserted_faculties = 0

with open(tsv_path, "r", encoding="utf-8") as f:
    reader = csv.reader(f, delimiter="\t")
    header = next(reader, None)
    
    idx = 1
    for row in reader:
        if not row or len(row) < 3:
            continue
        
        name = row[0].strip() if len(row) > 0 else ""
        college = row[1].strip() if len(row) > 1 else ""
        raw_email = row[2].strip() if len(row) > 2 else ""
        phone = row[3].strip() if len(row) > 3 else ""
        
        if phone == "—" or phone == "":
            phone = ""
            
        if not raw_email or not college:
            continue
            
        aishe_code = f"C-TSV-{idx:03d}"
        idx += 1
        
        # Split multiple emails if semicolon or comma separated
        email_list = [e.strip() for e in raw_email.replace(',', ';').split(';') if e.strip()]
        primary_email = email_list[0] if email_list else ""
        
        # 1. Insert into colleges table
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO colleges (aishe_code, name, state, district, web_url, college_type, university_name, imported_at, email)
                VALUES (?, ?, '', '', '', 'Imported TSV', ?, CURRENT_TIMESTAMP, ?)
            """, (aishe_code, college, college, primary_email))
            inserted_colleges += 1
        except Exception as e:
            print(f"Error inserting college {college}: {e}")
            
        # 2. Insert into faculty_emails table for each email
        for em in email_list:
            try:
                # Check if email already exists in faculty_emails
                cursor.execute("SELECT id FROM faculty_emails WHERE LOWER(TRIM(email)) = LOWER(TRIM(?))", (em,))
                existing = cursor.fetchone()
                if not existing:
                    cursor.execute("""
                        INSERT INTO faculty_emails (aishe_code, email, name, designation, department, source_url, page_kind, found_at)
                        VALUES (?, ?, ?, 'Placement Representative', 'Placement / TPO', 'table.tsv', 'manual_import', CURRENT_TIMESTAMP)
                    """, (aishe_code, em, name))
                    inserted_faculties += 1
                else:
                    print(f"Skipping duplicate email: {em}")
            except Exception as e:
                print(f"Error inserting faculty email {em}: {e}")

conn.commit()

# Print summary
cursor.execute("SELECT COUNT(*) FROM faculty_emails")
total_faculty = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges")
total_colleges = cursor.fetchone()[0]

conn.close()

print("=" * 60)
print(f"Import Complete!")
print(f"Colleges Inserted/Updated: {inserted_colleges}")
print(f"Faculty Emails Inserted: {inserted_faculties}")
print(f"Total Colleges in DB: {total_colleges}")
print(f"Total Faculty Emails in DB: {total_faculty}")
print("=" * 60)
