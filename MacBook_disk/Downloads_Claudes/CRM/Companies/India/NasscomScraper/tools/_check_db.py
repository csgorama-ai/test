import sqlite3

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
c = conn.cursor()

# Show companies around the Emerson mismatch
rows = c.execute('SELECT id, name, link FROM companies ORDER BY id LIMIT 20 OFFSET 1015').fetchall()
for r in rows:
    print(r)

print('---')
# Check for any names that look wrong / nav items
suspects = c.execute("""
SELECT name, link FROM companies 
WHERE name LIKE '%Load More%' OR name LIKE '%MEMBERSHIP%' OR name LIKE '%Search%'
   OR length(name) < 3 OR link LIKE '%nasscom.in/members%'
""").fetchall()
print('suspects:', suspects)

# ID gaps
print('min id', c.execute('SELECT MIN(id) FROM companies').fetchone()[0])
print('max id', c.execute('SELECT MAX(id) FROM companies').fetchone()[0])
print('count', c.execute('SELECT COUNT(*) FROM companies').fetchone()[0])
conn.close()
