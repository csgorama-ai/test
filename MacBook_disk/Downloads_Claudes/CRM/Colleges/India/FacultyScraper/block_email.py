import sqlite3

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db"

def block_email(name, email):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Insert into ignore_list
    cursor.execute("SELECT 1 FROM ignore_list WHERE email = ?", (email,))
    if not cursor.fetchone():
        cursor.execute("INSERT INTO ignore_list (name, email) VALUES (?, ?)", (name, email))
        print(f"Added {email} to ignore_list.")
    else:
        print(f"{email} is already in the ignore_list.")
        
    # Delete from faculty_emails to ensure it's not queued
    cursor.execute("DELETE FROM faculty_emails WHERE email = ?", (email,))
    print(f"Deleted {email} from faculty_emails (if it existed).")
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    block_email("VIJAY PRAKASH", "prakashbrother1982@gmail.com")
