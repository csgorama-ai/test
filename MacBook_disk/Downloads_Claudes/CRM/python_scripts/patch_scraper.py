import os

py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukri_scraper.py'
with open(py_path, 'r') as f:
    content = f.read()

# 1. Remove search_strings from config parsing
content = content.replace('''    db_path = config.get("search_db")
    search_strings = config.get("naukri_search_strings", [])

    if not search_strings:
        print("No search strings found in config!")
        sys.exit(1)''', '''    db_path = config.get("search_db")''')

# 2. Modify loop logic
old_loop_start = '''    cursor.execute(\'\'\'
        CREATE TABLE IF NOT EXISTS completed_queries (
            query TEXT UNIQUE
        )
    \'\'\')
    conn.commit()

    total_added = 0
    total_queries = len(search_strings)

    for idx, query in enumerate(search_strings, 1):
        # Skip if already completed
        cursor.execute("SELECT 1 FROM completed_queries WHERE query = ?", (query,))
        if cursor.fetchone():
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total_queries}] Skipping already completed query: '{query}'")
            continue
            
        print(f"\\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{idx}/{total_queries}] Searching for: '{query}'")'''

new_loop_start = '''    cursor.execute(\'\'\'
        CREATE TABLE IF NOT EXISTS search_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT UNIQUE,
            status TEXT DEFAULT 'pending'
        )
    \'\'\')
    conn.commit()

    cursor.execute("SELECT COUNT(*) FROM search_queries")
    total_queries = cursor.fetchone()[0]

    cursor.execute("SELECT id, query FROM search_queries WHERE status = 'pending'")
    pending_queries = cursor.fetchall()
    
    if not pending_queries:
        print(f"\\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ALL {total_queries} QUERIES HAVE BEEN COMPLETED! Add more to the database to continue.")
        conn.close()
        driver.quit()
        return

    total_added = 0

    # Start loop
    for idx, (query_id, query) in enumerate(pending_queries, 1):
        actual_idx = total_queries - len(pending_queries) + idx
        print(f"\\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{actual_idx}/{total_queries}] Searching for: '{query}'")'''

content = content.replace(old_loop_start, new_loop_start)

# 3. Modify end of loop logic
old_loop_end = '''        # Mark query as completed
        cursor.execute("INSERT OR IGNORE INTO completed_queries (query) VALUES (?)", (query,))
        conn.commit()'''

new_loop_end = '''        # Mark query as completed
        cursor.execute("UPDATE search_queries SET status = 'completed' WHERE id = ?", (query_id,))
        conn.commit()'''

content = content.replace(old_loop_end, new_loop_end)

with open(py_path, 'w') as f:
    f.write(content)
print('Updated naukri_scraper.py')
