import sqlite3
conn = sqlite3.connect('whatsapp_tracker.db')
cursor = conn.cursor()
cursor.execute("UPDATE ignore_list SET email = 'saksham14905@gmail.com' WHERE phone = '8295814905'")
conn.commit()
print("Updated Saksham's email in ignore_list")
