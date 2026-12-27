import json
import sqlite3

config_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json'
with open(config_path, 'r') as f:
    config = json.load(f)

search_strings = config.pop('naukri_search_strings', [])

# Save config without the massive list
with open(config_path, 'w') as f:
    json.dump(config, f, indent=4)

db_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/companies_india.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute('''
    CREATE TABLE IF NOT EXISTS search_queries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT UNIQUE,
        status TEXT DEFAULT 'pending'
    )
''')

# Insert the 500 strings
inserted = 0
for query in search_strings:
    try:
        cursor.execute("INSERT OR IGNORE INTO search_queries (query, status) VALUES (?, 'pending')", (query,))
        inserted += cursor.rowcount
    except Exception as e:
        print('Error:', e)
        
conn.commit()
print(f'Successfully migrated {len(search_strings)} queries to the Database (inserted {inserted} unique rows).')
