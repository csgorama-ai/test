import sys
import sqlite3
from project_paths import resolve_db_path

def main():
    if len(sys.argv) < 2:
        print("Usage: python block_emails.py <email1> [<email2> ...]")
        sys.exit(1)
        
    emails = sys.argv[1:]
    
    db = resolve_db_path()
    conn = sqlite3.connect(db)
    c = conn.cursor()
    
    # Ensure table exists
    c.execute("CREATE TABLE IF NOT EXISTS ignore_list (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT, added_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    
    added_count = 0
    for email in emails:
        email = email.strip().lower()
        if email:
            # Check if it already exists
            c.execute("SELECT 1 FROM ignore_list WHERE email = ?", (email,))
            if not c.fetchone():
                c.execute("INSERT INTO ignore_list (email) VALUES (?)", (email,))
                print(f"✅ Added to blocklist: {email}")
                added_count += 1
            else:
                print(f"⚠️ Already in blocklist: {email}")
                
    if added_count > 0:
        conn.commit()
    conn.close()
    
    print(f"\nDone. {added_count} new email(s) blocked.")

if __name__ == "__main__":
    main()
