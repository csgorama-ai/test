import sqlite3
import subprocess
import sys

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
c = conn.cursor()
print('tables:', c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
print('count:', c.execute('SELECT COUNT(*) FROM companies').fetchone()[0])
print('sample:', c.execute('SELECT * FROM companies LIMIT 5').fetchall())
print('last:', c.execute('SELECT * FROM companies ORDER BY id DESC LIMIT 5').fetchall())
conn.close()

subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'pymupdf', '-q'])
import fitz
doc = fitz.open('screencapture-nasscom-in-members-listing-2026-08-06-09_57_01.pdf')
print('pages:', doc.page_count)
for i in range(min(2, doc.page_count)):
    t = doc[i].get_text()
    print('--- page', i, 'len', len(t), '---')
    print(t[:3000] if t else '(no text)')
print('images on page 0:', len(doc[0].get_images()))
