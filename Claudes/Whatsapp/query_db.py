import sqlite3

db_path = r"/Users/sandeepjain/Downloads/Claudes/Whatsapp/whatsapp_tracker.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Find all records with names that sound like Shreekar
cursor.execute("SELECT * FROM candidates WHERE name LIKE '%Shreekar%' OR name LIKE '%Nyayapathi%';")
rows = cursor.fetchall()
print("Results for Shreekar/Nyayapathi:")
for row in rows:
    print(row)

# Let's also check for names starting with "Shre" just in case
cursor.execute("SELECT * FROM candidates WHERE name LIKE 'Shre%';")
rows = cursor.fetchall()
print("\nResults for 'Shre%':")
for row in rows:
    print(row)

conn.close()
