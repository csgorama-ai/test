import sqlite3
import os

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/wellfound.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('''
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            website TEXT,
            status TEXT DEFAULT 'pending',
            has_captcha INTEGER DEFAULT 0
        )
    ''')
    
    # Run migration if column doesn't exist
    try:
        conn.execute('ALTER TABLE companies ADD COLUMN has_captcha INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        pass # Column already exists
        
    conn.execute('''
        CREATE TABLE IF NOT EXISTS emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER,
            email TEXT UNIQUE,
            FOREIGN KEY(company_id) REFERENCES companies(id)
        )
    ''')
    conn.commit()
    return conn

def insert_company(conn, name, website):
    try:
        conn.execute(
            'INSERT OR IGNORE INTO companies (name, website) VALUES (?, ?)',
            (name, website)
        )
        conn.commit()
    except sqlite3.Error as e:
        print(f"DB Error inserting company: {e}")

def get_pending_companies(conn):
    return conn.execute(
        "SELECT id, name, website FROM companies WHERE status = 'pending'"
    ).fetchall()

def mark_company_status(conn, company_id, status):
    conn.execute(
        'UPDATE companies SET status = ? WHERE id = ?',
        (status, company_id)
    )
    conn.commit()

def mark_captcha(conn, company_id):
    conn.execute(
        'UPDATE companies SET has_captcha = 1, status = ? WHERE id = ?',
        ('captcha', company_id)
    )
    conn.commit()

def insert_emails(conn, company_id, emails):
    for email in emails:
        try:
            conn.execute(
                'INSERT OR IGNORE INTO emails (company_id, email) VALUES (?, ?)',
                (company_id, email)
            )
        except sqlite3.Error:
            pass
    conn.commit()
