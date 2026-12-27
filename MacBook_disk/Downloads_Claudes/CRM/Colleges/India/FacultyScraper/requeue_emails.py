import sqlite3
from project_paths import resolve_db_path

def requeue_junk_names():
    conn = sqlite3.connect(resolve_db_path())
    cursor = conn.cursor()
    
    query = """
    DELETE FROM campaign_deliveries 
    WHERE faculty_id IN (
        SELECT id FROM faculty_emails 
        WHERE LOWER(name) LIKE '%email id%' 
           OR LOWER(name) LIKE '%email address%' 
           OR LOWER(name) = 'email'
    )
    """
    
    cursor.execute(query)
    deleted_rows = cursor.rowcount
    conn.commit()
    conn.close()
    
    print(f"Successfully removed {deleted_rows} records from the campaign_deliveries tracking table.")
    print("These emails have now been put back in the queue for the next cycle.")

if __name__ == "__main__":
    requeue_junk_names()
