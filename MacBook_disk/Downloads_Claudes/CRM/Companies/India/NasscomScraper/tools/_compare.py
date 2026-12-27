# Count and analyze link.txt vs DB
from urllib.parse import urlparse
import sqlite3

with open('link.txt', encoding='utf-8') as f:
    links = [ln.strip() for ln in f if ln.strip()]

print('total links in link.txt:', len(links))

# Find company link range: first non-nasscom after start
def is_nav(url):
    u = url.lower()
    nav_hosts = ['nasscom.in', 'nasscomfoundation.org', 'youtube.com', 'x.com', 'instagram.com', 'linkedin.com/company/nasscom', 'facebook.com/nasscom']
    return any(h in u for h in nav_hosts)

company_links = [l for l in links if not is_nav(l)]
print('non-nav links:', len(company_links))
print('first 5 company:', company_links[:5])
print('last 5 company:', company_links[-5:])

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
c = conn.cursor()
rows = c.execute('SELECT name, link FROM companies ORDER BY id').fetchall()
print('db count:', len(rows))
print('db first 3:', rows[:3])
print('db last 3:', rows[-3:])

# Compare links
db_links = [r[1] for r in rows]
print('link.txt company[0] == db[0]?', company_links[0] == db_links[0] if company_links and db_links else None)
print('counts match?', len(company_links) == len(db_links))

# Check alignment
mismatches = 0
for i, (name, link) in enumerate(rows):
    if i >= len(company_links):
        break
    if link.rstrip('/') != company_links[i].rstrip('/') and link != company_links[i]:
        mismatches += 1
        if mismatches <= 5:
            print(f'mismatch {i}: db={link!r} txt={company_links[i]!r} name={name}')
print('total mismatches (loose):', mismatches)
conn.close()
