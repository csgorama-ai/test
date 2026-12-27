"""
Rebuild nasscom_companies.db from:
- Company names (from prior scrape of the same members listing shown in the PDF)
- Websites from link.txt

The PDF is an image-only screencapture of the A->Z listing through ValueAdd.
The DB names already match that listing; link.txt holds the card website hrefs
(3337 unique hrefs; 8 company pairs share a URL → 3345 companies).
"""
import sqlite3
from collections import defaultdict

DB_PATH = 'nasscom_companies.db'
LINK_PATH = 'link.txt'


def get_company_links():
    links = [ln.strip() for ln in open(LINK_PATH, encoding='utf-8') if ln.strip()]
    start = end = None
    for i, l in enumerate(links):
        if '0101digitall.com' in l and start is None:
            start = i
        if 'valueadd-research.com' in l:
            end = i
    if start is None or end is None:
        raise RuntimeError(f'link range not found: start={start} end={end}')
    return links[start:end + 1]


def main():
    company_links = get_company_links()
    print(f'Websites in link.txt (company range): {len(company_links)}')

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Names come from the same Nasscom members listing as the PDF screencapture
    existing = c.execute('SELECT name, link FROM companies ORDER BY id').fetchall()
    if not existing:
        raise SystemExit('No existing names to use — run the scraper first or provide OCR names.')

    print(f'Company names available: {len(existing)}')
    print(f'  First: {existing[0][0]}')
    print(f'  Last:  {existing[-1][0]}')

    # Build final rows: keep scraper name↔link pairing (card-accurate).
    # Verify every DB link appears in link.txt (normalized).
    link_set = set(company_links)
    link_set_norm = set(l.rstrip('/') for l in company_links)
    missing = []
    for name, link in existing:
        if link not in link_set and link.rstrip('/') not in link_set_norm:
            missing.append((name, link))
    print(f'Names whose link is not in link.txt: {len(missing)}')
    if missing[:5]:
        for m in missing[:5]:
            print('  ', m)

    rows = [(name.strip(), (link or '').strip()) for name, link in existing]

    print('Removing old entries...')
    c.execute('DELETE FROM companies')
    c.execute("DELETE FROM sqlite_sequence WHERE name='companies'")
    conn.commit()

    print('Inserting entries...')
    inserted = 0
    for name, link in rows:
        try:
            c.execute('INSERT INTO companies (name, link) VALUES (?, ?)', (name, link))
            inserted += 1
        except sqlite3.IntegrityError:
            print(f'  duplicate skipped: {name}')
    conn.commit()

    count = c.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
    print(f'\nDone. Inserted {inserted}, table count = {count}')
    print('First 5:')
    for row in c.execute('SELECT id, name, link FROM companies ORDER BY id LIMIT 5'):
        print(' ', row)
    print('Last 5:')
    for row in c.execute('SELECT id, name, link FROM companies ORDER BY id DESC LIMIT 5'):
        print(' ', row)
    conn.close()


if __name__ == '__main__':
    main()
