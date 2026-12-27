import sqlite3
import os
import datetime

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Brevo/brevo_tracker.db"

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS brevo_usage (
            sender_email TEXT PRIMARY KEY,
            date_sent TEXT,
            sent_count INTEGER DEFAULT 0,
            consecutive_failures INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

def get_brevo_today():
    now = datetime.datetime.now()
    brevo_dt = now - datetime.timedelta(hours=5, minutes=30)
    return brevo_dt.date().isoformat()

def get_status(sender_email):
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    today = get_brevo_today()
    cursor.execute('SELECT date_sent, sent_count, consecutive_failures FROM brevo_usage WHERE sender_email = ?', (sender_email,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return {'sent_today': 0, 'consecutive_failures': 0}
        
    date_sent, sent_count, failures = row
    if date_sent != today:
        return {'sent_today': 0, 'consecutive_failures': 0}
        
    return {'sent_today': sent_count, 'consecutive_failures': failures}

def record_success(sender_email):
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    today = get_brevo_today()
    
    cursor.execute('SELECT date_sent FROM brevo_usage WHERE sender_email = ?', (sender_email,))
    row = cursor.fetchone()
    if not row or row[0] != today:
        cursor.execute('''
            INSERT OR REPLACE INTO brevo_usage (sender_email, date_sent, sent_count, consecutive_failures) 
            VALUES (?, ?, 1, 0)
        ''', (sender_email, today))
    else:
        cursor.execute('''
            UPDATE brevo_usage 
            SET sent_count = sent_count + 1, consecutive_failures = 0 
            WHERE sender_email = ?
        ''', (sender_email,))
    
    conn.commit()
    conn.close()

def record_failure(sender_email):
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    today = get_brevo_today()
    
    cursor.execute('SELECT date_sent FROM brevo_usage WHERE sender_email = ?', (sender_email,))
    row = cursor.fetchone()
    if not row or row[0] != today:
        cursor.execute('''
            INSERT OR REPLACE INTO brevo_usage (sender_email, date_sent, sent_count, consecutive_failures) 
            VALUES (?, ?, 0, 1)
        ''', (sender_email, today))
    else:
        cursor.execute('''
            UPDATE brevo_usage 
            SET consecutive_failures = consecutive_failures + 1 
            WHERE sender_email = ?
        ''', (sender_email,))
    
    conn.commit()
    conn.close()
