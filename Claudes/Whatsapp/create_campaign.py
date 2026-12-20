import sqlite3, time
conn = sqlite3.connect('whatsapp_tracker.db')
c = conn.cursor()
created_at = time.strftime('%Y-%m-%d')
c.execute('INSERT OR IGNORE INTO campaigns (name, description, created_at, status) VALUES (?, ?, ?, ?)', ('makeup_demo_jul_24', 'Google Meet Makeup Demo Invite - Jul 24 2026', created_at, 'active'))
conn.commit()
print('Campaign created successfully.')
