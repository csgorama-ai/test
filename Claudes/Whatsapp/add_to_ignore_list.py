import sqlite3

def add_to_ignore_list(name, email=None, phone=None):
    from brevo_email_sender import init_db
    init_db()  # Ensure table exists and has latest schema
    
    conn = sqlite3.connect('whatsapp_tracker.db')
    cursor = conn.cursor()
    
    # Auto-fetch missing phone from candidates table
    if email and not phone:
        cursor.execute("SELECT mobile_formatted FROM candidates WHERE username = ? COLLATE NOCASE", (email,))
        row = cursor.fetchone()
        if row and row[0]:
            phone = row[0]
            print(f"Auto-fetched phone number {phone} for {email} from candidates database.")
            
    # Auto-fetch missing email from candidates table
    if phone and not email:
        cursor.execute("SELECT username FROM candidates WHERE mobile_formatted = ?", (phone,))
        row = cursor.fetchone()
        if row and row[0] and '@' in row[0]:
            email = row[0]
            print(f"Auto-fetched email {email} for {phone} from candidates database.")
    
    # Check if already exists to avoid duplicates
    if email:
        cursor.execute("SELECT id FROM ignore_list WHERE email = ?", (email,))
        if cursor.fetchone():
            print(f"{name} ({email}) is already in the ignore list.")
            return
            
    if phone:
        cursor.execute("SELECT id FROM ignore_list WHERE phone = ?", (phone,))
        if cursor.fetchone():
            print(f"{name} ({phone}) is already in the ignore list.")
            return
            
    cursor.execute("INSERT INTO ignore_list (name, email, phone) VALUES (?, ?, ?)", (name, email, phone))
    conn.commit()
    conn.close()
    print(f"Successfully added {name} to the ignore list (Email: {email}, Phone: {phone}).")

if __name__ == "__main__":
    print("Adding Saksham Arora to ignore list...")
    add_to_ignore_list("Saksham Arora", email=None, phone="8295814905")
