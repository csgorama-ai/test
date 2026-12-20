import sqlite3

from tweet_paths import DB_PATH

CATEGORY = "PMC_Complaint_Closure_Process"
BASE_TWEET = (
    "Why are complaints being marked as \"Closed\" without actually resolving the issue or confirming with the complainant? "
    "Closing tickets without verification only reduces numbers on paper—it doesn't solve citizens' problems. "
    "Please ensure complaints are closed only after proper resolution and citizen confirmation."
)
DAILY_HANDLE = "@PMCPune #Pune #PMC #CitizenServices"


def ensure_table_exists(cursor):
    columns = [
        "id INTEGER PRIMARY KEY AUTOINCREMENT",
        "category TEXT UNIQUE",
        "tweet_text TEXT",
        "daily_handle TEXT",
    ]
    for i in range(1, 32):
        columns.append(f"day_{i} TEXT")

    query = f"CREATE TABLE IF NOT EXISTS tweets ({', '.join(columns)})"
    cursor.execute(query)


def save_to_db(category, tweet_text, daily_handle, handles_list):
    # Pad/truncate to 31 day columns.
    days = []
    for i in range(31):
        if i < len(handles_list):
            days.append(handles_list[i])
        else:
            days.append("")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    ensure_table_exists(cursor)

    cursor.execute("SELECT id FROM tweets WHERE category=?", (category,))
    if cursor.fetchone():
        print(f"[{category}] already exists. Updating existing row.")
        update_query = "UPDATE tweets SET tweet_text=?, daily_handle=?"
        params = [tweet_text, daily_handle]
        for i in range(1, 32):
            update_query += f", day_{i}=?"
            params.append(days[i - 1])
        update_query += " WHERE category=?"
        params.append(category)
        cursor.execute(update_query, tuple(params))
    else:
        insert_query = "INSERT INTO tweets (category, tweet_text, daily_handle"
        for i in range(1, 32):
            insert_query += f", day_{i}"
        insert_query += ") VALUES (?, ?, ?"
        for _ in range(1, 32):
            insert_query += ", ?"
        insert_query += ")"

        params = [category, tweet_text, daily_handle] + days
        cursor.execute(insert_query, tuple(params))

    conn.commit()
    conn.close()
    print(f"Saved [{category}]")


def migrate_pmc_complaint_closure():
    save_to_db(CATEGORY, BASE_TWEET, DAILY_HANDLE, [])


if __name__ == "__main__":
    print("Starting PMC Complaint Closure migration...")
    migrate_pmc_complaint_closure()
    print("Migration complete.")
