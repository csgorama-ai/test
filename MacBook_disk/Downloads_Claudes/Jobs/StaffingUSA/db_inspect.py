import sqlite3

db_path = r'/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/db/staffing_usa.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

print("--- TABLES ---")
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = c.fetchall()
for t in tables:
    table_name = t[0]
    print(table_name)
    c.execute(f"PRAGMA table_info({table_name})")
    columns = c.fetchall()
    print("  Cols:", [col[1] for col in columns])

print("\n--- DATA ---")
# If there is a table for ignores, check it
if 'ignore_list' in [t[0] for t in tables]:
    print("Found ignore_list table")
