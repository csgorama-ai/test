import sqlite3

conn = sqlite3.connect(r'/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/bangladesh/colleges_bangladesh.db')
cursor = conn.cursor()

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh")
total = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh WHERE website != '' AND website IS NOT NULL")
has_website = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh WHERE email != '' AND email IS NOT NULL AND email != 'NONE_FOUND'")
has_email = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh WHERE email = 'NONE_FOUND'")
none_found = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh WHERE website = '' OR website IS NULL")
no_website = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM colleges_bangladesh WHERE website != '' AND website IS NOT NULL AND (email = '' OR email IS NULL)")
pending = cursor.fetchone()[0]

print(f"Total colleges: {total}")
print(f"Has website: {has_website}")
print(f"Has real email: {has_email}")
print(f"Marked NONE_FOUND: {none_found}")
print(f"No website at all: {no_website}")
print(f"Still pending (has website, no email): {pending}")
print()
print("Sample colleges with websites:")
cursor.execute("SELECT name, website, email FROM colleges_bangladesh WHERE website != '' AND website IS NOT NULL LIMIT 10")
samples = cursor.fetchall()
for s in samples:
    print(f"  Name: {s[0]}")
    print(f"  Website: {s[1]}")
    print(f"  Email: {s[2]}")
    print()

conn.close()
