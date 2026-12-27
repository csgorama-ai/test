import sqlite3
for path in [r'/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/companies_india.db', r'/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/companies_india.db']:
    try:
        conn = sqlite3.connect(path)
        c = conn.cursor()
        c.execute('SELECT COUNT(*) FROM companies')
        total = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM companies WHERE category='Naukri Scraper'")
        naukri = c.fetchone()[0]
        print(path, 'Total:', total, 'Naukri:', naukri)
    except Exception as e:
        print(path, 'Error:', e)
