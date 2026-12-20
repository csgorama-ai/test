import os
import pandas as pd
import sqlite3

directory = r"/Users/sandeepjain/Downloads/Claudes/Whatsapp"

print("Searching in CSV and XLSX...")
for file in os.listdir(directory):
    if file.endswith(".csv"):
        try:
            df = pd.read_csv(os.path.join(directory, file), dtype=str)
            mask = df.apply(lambda row: row.astype(str).str.contains('Shreekar|Nyayapathi', case=False, na=False).any(), axis=1)
            if mask.any():
                print(f"Found in {file}:")
                print(df[mask])
        except Exception as e:
            print(f"Error reading {file}: {e}")
    elif file.endswith(".xlsx"):
        try:
            df = pd.read_excel(os.path.join(directory, file), dtype=str)
            mask = df.apply(lambda row: row.astype(str).str.contains('Shreekar|Nyayapathi', case=False, na=False).any(), axis=1)
            if mask.any():
                print(f"Found in {file}:")
                print(df[mask])
        except Exception as e:
            print(f"Error reading {file}: {e}")

print("Searching in SQLite DB...")
db_path = os.path.join(directory, "whatsapp_tracker.db")
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    for table_name in tables:
        table_name = table_name[0]
        try:
            df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
            mask = df.apply(lambda row: row.astype(str).str.contains('Shreekar|Nyayapathi', case=False, na=False).any(), axis=1)
            if mask.any():
                print(f"Found in DB table {table_name}:")
                print(df[mask])
        except Exception as e:
            print(f"Error reading table {table_name}: {e}")
    conn.close()
