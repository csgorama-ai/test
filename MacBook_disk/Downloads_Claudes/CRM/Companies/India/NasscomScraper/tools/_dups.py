# Count how many times emerson appears in link.txt and check duplicate links in DB
from collections import Counter
import sqlite3

links = [ln.strip() for ln in open('link.txt', encoding='utf-8') if ln.strip()]
company_links = links[21:3358]
print('emerson count in company_links:', sum(1 for l in company_links if 'emerson' in l.lower()))
print('emerson lines:', [l for l in company_links if 'emerson' in l.lower()])

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
c = conn.cursor()
dup_links = c.execute('''
SELECT link, COUNT(*) as cnt FROM companies 
GROUP BY link HAVING cnt > 1 ORDER BY cnt DESC LIMIT 20
''').fetchall()
print('duplicate links in DB (top 20):')
for d in dup_links:
    print(d)
    for row in c.execute('SELECT name FROM companies WHERE link=?', (d[0],)):
        print('  ', row[0])

print('total duplicate-link extra rows:', 
      c.execute('SELECT SUM(cnt-1) FROM (SELECT COUNT(*) as cnt FROM companies GROUP BY link HAVING cnt > 1)').fetchone())
conn.close()

# Difference explanation: 3345 - 3337 = 8
# Maybe 8 duplicate link occurrences that appear only once in link.txt?
