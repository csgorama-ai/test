import sqlite3
import pandas as pd
import os

DB_FILE = "whatsapp_tracker.db"
REPORT_FILE = "whatsapp_delivery_report.xlsx"

def generate_report():
    if not os.path.exists(DB_FILE):
        print(f"[Error] Database file {DB_FILE} not found. Please run the sender script first.")
        return

    print("[Report] Querying database...")
    conn = sqlite3.connect(DB_FILE)
    df = pd.read_sql_query("SELECT id, name, mobile_raw, mobile_formatted, status, sent_time, error_message FROM candidates ORDER BY id ASC", conn)
    conn.close()

    # Generate summary stats
    total = len(df)
    sent = len(df[df['status'] == 'sent'])
    invalid = len(df[df['status'] == 'invalid_number'])
    failed = len(df[df['status'] == 'failed'])
    pending = len(df[df['status'] == 'pending'])

    print(f"\nDelivery Status Summary:")
    print(f"------------------------")
    print(f"Total Contacts:  {total}")
    print(f"Successfully Sent: {sent}")
    print(f"Invalid Numbers:   {invalid}")
    print(f"Failed (Retriable): {failed}")
    print(f"Pending:           {pending}")
    print(f"------------------------")

    print(f"[Report] Writing to Excel: {REPORT_FILE}...")
    df.to_excel(REPORT_FILE, index=False)
    print("[Report] Excel report generated successfully!")

if __name__ == "__main__":
    generate_report()
