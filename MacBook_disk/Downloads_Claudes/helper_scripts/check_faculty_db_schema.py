import sqlite3
import csv

db_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cursor.fetchall()]
print("Tables in DB:", tables)

for t in tables:
    cursor.execute(f"PRAGMA table_info({t})")
    cols = cursor.fetchall()
    print(f"\nTable: {t}")
    for c in cols:
        print(" ", c[1], c[2])

conn.close()
