import sqlite3

db_path = r'/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/db/staffing_usa.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

# Insert the email into email_sent so it gets filtered out by the sender script
c.execute("""
INSERT INTO email_sent (email, status, error_message, sent_at) 
VALUES (?, ?, ?, ?) 
ON CONFLICT(email) DO UPDATE SET status='ignored'
""", ('srinivasarao.sh@adityatekkali.edu.in', 'ignored', 'Manually ignored by user', '2026-08-01T15:00:00'))

conn.commit()
print("Email added to ignore list (email_sent table) successfully.")
conn.close()
