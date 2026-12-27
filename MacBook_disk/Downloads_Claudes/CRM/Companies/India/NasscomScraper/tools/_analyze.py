import sqlite3

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
c = conn.cursor()
total = c.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
empty = c.execute("SELECT COUNT(*) FROM companies WHERE link IS NULL OR link=''").fetchall()[0][0]
print('total', total, 'empty links', empty)

# companies with empty links
for row in c.execute("SELECT id, name, link FROM companies WHERE link IS NULL OR link=''"):
    print('empty:', row)

# Check if names in DB match PDF order by comparing to what we'd expect
# Also: export all names and see if we can rebuild from names + link.txt

# Analyze link.txt structure more carefully - maybe some companies have no website
# meaning link.txt has ONLY companies with websites

links = [ln.strip() for ln in open('link.txt', encoding='utf-8') if ln.strip()]
# company links are lines 22 to 3358 (1-indexed) = indices 21..3357
company_links = links[21:3358]
print('company_links from slice:', len(company_links))
print('first', company_links[0])
print('last', company_links[-1])

# Get all db links in order
db_rows = c.execute('SELECT name, link FROM companies ORDER BY id').fetchall()
db_with_links = [(n, l) for n, l in db_rows if l]
print('db with links:', len(db_with_links))

# Find where alignment breaks between consecutive db links and company_links
# Walk through db links and match against company_links sequence
j = 0
aligned = 0
for i, (name, link) in enumerate(db_with_links):
    if j < len(company_links) and (link == company_links[j] or link.rstrip('/') == company_links[j].rstrip('/')):
        aligned += 1
        j += 1
    else:
        # try to find link ahead in company_links
        found = False
        for k in range(j, min(j+5, len(company_links))):
            if link == company_links[k] or link.rstrip('/') == company_links[k].rstrip('/'):
                print(f'skip {k-j} links at db_idx={i} name={name}: skipped={company_links[j:k]}')
                j = k + 1
                aligned += 1
                found = True
                break
        if not found:
            print(f'UNMATCHED db_idx={i} name={name} link={link} expected_near={company_links[j:j+2] if j < len(company_links) else None}')
            if i > 100:
                break

print('aligned', aligned, 'j ended at', j)
conn.close()
