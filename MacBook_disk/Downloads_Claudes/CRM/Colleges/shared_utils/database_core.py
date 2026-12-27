import sqlite3
import os

def _get_table_name(country: str) -> str:
    return f"colleges_{country.replace(' ', '_').lower()}"

def init_db(db_path: str = "colleges.db") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    # Tables are created dynamically per country in insert_college to ensure 
    # the correct table exists without having to hardcode the countries here.
    return conn

def insert_college(conn: sqlite3.Connection, country: str, name: str, city: str,
                   website: str, affiliation: str, inst_type: str, source: str,
                   profile_url: str = ""):
    table_name = _get_table_name(country)

    # Ensure table exists
    conn.execute(f'''
        CREATE TABLE IF NOT EXISTS {table_name} (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT,
            city        TEXT,
            website     TEXT,
            profile_url TEXT,
            university_affiliation TEXT,
            institution_type TEXT,
            source      TEXT,
            UNIQUE(name, source)
        )
    ''')

    # Add profile_url column if upgrading an existing DB that lacks it
    try:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN profile_url TEXT")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # Column already exists

    try:
        conn.execute(f'''
            INSERT OR IGNORE INTO {table_name}
            (name, city, website, profile_url, university_affiliation, institution_type, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (name, city, website, profile_url, affiliation, inst_type, source))
        conn.commit()
        return True
    except sqlite3.Error as e:
        print(f"DB Error inserting {name}: {e}")
        return False

def get_colleges_count(conn: sqlite3.Connection, country: str, source: str) -> int:
    table_name = _get_table_name(country)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table_name} WHERE source = ?", (source,)).fetchone()[0]
    except sqlite3.Error:
        return 0
