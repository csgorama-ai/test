import os
import sqlite3

count = 0
for root, dirs, files in os.walk(r'/Users/sandeepjain/Downloads/Claudes/Jobs'):
    for file in files:
        if file.endswith('.db'):
            path = os.path.join(root, file)
            try:
                conn = sqlite3.connect(path)
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                tables = [r[0] for r in cursor.fetchall()]
                for t in tables:
                    if t.endswith('_sponsors') or t == 'h1b_employers' or t == 'canada_sponsors' or t == 'employers':
                        # Check if careers_url exists
                        cursor.execute(f"PRAGMA table_info({t})")
                        cols = [c[1] for c in cursor.fetchall()]
                        if 'careers_url' not in cols:
                            cursor.execute(f"ALTER TABLE {t} ADD COLUMN careers_url TEXT")
                            count += 1
                            print(f'Added careers_url to {file} -> {t}')
                conn.commit()
                conn.close()
            except Exception as e:
                print(f'Error processing {file}: {e}')

print(f'Total tables updated: {count}')
