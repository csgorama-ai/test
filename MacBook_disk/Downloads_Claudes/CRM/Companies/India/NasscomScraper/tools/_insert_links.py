"""Clear nasscom_companies and insert websites from link.txt (company range only)."""
import sqlite3
from urllib.parse import urlparse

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


def name_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    return host or url


def main():
    company_links = get_company_links()
    print(f'Company websites in link.txt: {len(company_links)}')

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Ensure table exists
    c.execute('''
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            link TEXT,
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    old = c.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
    print(f'Old entries: {old}')

    print('Removing old entries...')
    c.execute('DELETE FROM companies')
    c.execute("DELETE FROM sqlite_sequence WHERE name='companies'")
    conn.commit()

    print('Inserting links...')
    inserted = 0
    skipped = 0
    seen_names = set()
    for link in company_links:
        name = name_from_url(link)
        # UNIQUE on name — disambiguate shared hosts / duplicates
        base = name
        n = 2
        while name in seen_names:
            name = f'{base} ({n})'
            n += 1
        seen_names.add(name)
        try:
            c.execute('INSERT INTO companies (name, link) VALUES (?, ?)', (name, link))
            inserted += 1
        except sqlite3.IntegrityError:
            skipped += 1
            print(f'  skip: {name} -> {link}')

    conn.commit()
    count = c.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
    print(f'\nDone. Inserted {inserted}, skipped {skipped}, table count = {count}')
    print('First 5:')
    for row in c.execute('SELECT id, name, link FROM companies ORDER BY id LIMIT 5'):
        print(' ', row)
    print('Last 5:')
    for row in c.execute('SELECT id, name, link FROM companies ORDER BY id DESC LIMIT 5'):
        print(' ', row)
    conn.close()


if __name__ == '__main__':
    main()
