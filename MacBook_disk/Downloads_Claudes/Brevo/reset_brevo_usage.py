import sqlite3
import os

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Brevo/brevo_tracker.db"

def reset_usage():
    if not os.path.exists(DB_PATH):
        print("[Status] brevo_tracker.db does not exist.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM brevo_usage")
    conn.commit()
    conn.close()
    print("[✓] Local Brevo tracker usage logs reset successfully!")

if __name__ == "__main__":
    reset_usage()
