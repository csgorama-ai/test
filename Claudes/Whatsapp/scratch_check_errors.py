import sqlite3
conn = sqlite3.connect('whatsapp_tracker.db')
c = conn.cursor()
c.execute("SELECT error_message, count(*) FROM campaign_deliveries WHERE status='failed_sms' GROUP BY error_message")
rows = c.fetchall()
print("Campaign Deliveries Errors:")
for row in rows:
    print(row)

c.execute("SELECT error_message, count(*) FROM candidates WHERE status='failed_sms' GROUP BY error_message")
rows2 = c.fetchall()
print("\nCandidates Errors:")
for row in rows2:
    print(row)
conn.close()
