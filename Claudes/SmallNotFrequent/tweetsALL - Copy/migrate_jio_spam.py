import sqlite3

from tweet_paths import DB_PATH

def save_to_db(category, tweet_text, daily_handle, handles_list):
    # Pad to 31
    days = []
    for i in range(31):
        if i < len(handles_list):
            days.append(handles_list[i])
        else:
            days.append("")
            
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id FROM tweets WHERE category=?", (category,))
    if cursor.fetchone():
        print(f"[{category}] already exists in DB. Deleting to recreate.")
        cursor.execute("DELETE FROM tweets WHERE category=?", (category,))

    insert_query = "INSERT INTO tweets (category, tweet_text, daily_handle"
    for i in range(1, 32):
        insert_query += f", day_{i}"
    insert_query += ") VALUES (?, ?, ?"
    for i in range(1, 32):
        insert_query += ", ?"
    insert_query += ")"
    
    params = [category, tweet_text, daily_handle] + days
    cursor.execute(insert_query, tuple(params))
    conn.commit()
    conn.close()
    print(f"Migrated [{category}]")

def migrate_jio_spam():
    base_tweet = "Why are you marking transaction calls from Urban Company, Uber and every provider as SPAM !!"
    daily_handle = "@JioCare @reliancejio @TRAI @DoT_India"
    save_to_db("Jio_Spam_Call", base_tweet, daily_handle, [])

if __name__ == "__main__":
    print("Starting Migration for Jio Spam Call...")
    migrate_jio_spam()
    print("Migration Complete.")
