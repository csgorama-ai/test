import sqlite3, os

db = r'/Users/sandeepjain/Downloads/Claudes/LinkedIn_post/linkedin_posts.db'
print('File exists:', os.path.exists(db))
print('File size (bytes):', os.path.getsize(db) if os.path.exists(db) else 'N/A')

conn = sqlite3.connect(db)
tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
print('Tables:', tables)
if tables:
    count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()
    print('Row count:', count)
    row12 = conn.execute("SELECT day, substr(content,1,100) FROM posts WHERE day=12").fetchone()
    print('Day 12 sample:', row12)
conn.close()
