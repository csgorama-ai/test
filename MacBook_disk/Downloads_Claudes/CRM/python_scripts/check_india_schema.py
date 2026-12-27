import sqlite3
for db, label in [
    (r'/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/companies_india.db', 'companies_india'),
    (r'/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db', 'nasscom_companies'),
]:
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cur.fetchall()
    print(f'\n=== {label} ===')
    for t in tables:
        cur.execute(f'PRAGMA table_info("{t[0]}")')
        cols = [c[1] for c in cur.fetchall()]
        cur.execute(f'SELECT COUNT(*) FROM "{t[0]}"')
        count = cur.fetchone()[0]
        print(f'  {t[0]} ({count} rows): {cols}')
    conn.close()
