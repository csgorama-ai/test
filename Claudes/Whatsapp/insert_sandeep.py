import sqlite3
import time

conn = sqlite3.connect('whatsapp_tracker.db')
c = conn.cursor()

timestamp = time.strftime('%Y/%m/%d %I:%M:%S %p GMT+5:30')
username = 'CSGORAMA@gmail.com'
name = 'Sandeep Jain'
mobile_raw = '9860090620'
mobile_formatted = '919860090620'

try:
    c.execute('''
        INSERT INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status)
        VALUES (?, ?, ?, ?, ?, 'pending')
    ''', (timestamp, username, name, mobile_raw, mobile_formatted))
    print(f"Inserted {name} ({mobile_formatted})")
except sqlite3.IntegrityError:
    print(f"{mobile_formatted} already exists.")
    
conn.commit()
conn.close()
