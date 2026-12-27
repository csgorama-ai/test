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
                
                # Check tables and update NOT_FOUND
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                tables = cursor.fetchall()
                for table in tables:
                    table_name = table[0]
                    # Check if table has a 'website' column
                    cursor.execute(f"PRAGMA table_info({table_name})")
                    columns = [info[1] for info in cursor.fetchall()]
                    if 'website' in columns:
                        cursor.execute(f"UPDATE {table_name} SET website = NULL WHERE website = 'NOT_FOUND'")
                        rows_affected = cursor.rowcount
                        if rows_affected > 0:
                            print(f"Reset {rows_affected} NOT_FOUND rows in {file} -> {table_name}")
                            count += rows_affected
                conn.commit()
                conn.close()
            except Exception as e:
                pass

print(f"Total past failures reset to be scraped again: {count}")
