import sqlite3
import os

db_path = r"/Users/sandeepjain/Downloads/Claudes/Whatsapp/iic_whatsapp_tracker.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Reset names
cursor.execute("UPDATE candidates SET name = '' WHERE name LIKE 'Candidate_%'")

# Reset candidate status
cursor.execute("UPDATE candidates SET status = 'pending', sent_time = NULL WHERE status = 'sent_sms'")

# Delete campaign deliveries
cursor.execute("DELETE FROM campaign_deliveries")

conn.commit()
conn.close()

print("Database reset successfully.")
