import sqlite3
import os
import logging

logger = logging.getLogger(__name__)

DB_PATH = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "naukri_jobs.db"))

def init_naukri_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS applied_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT UNIQUE,
            job_url TEXT,
            job_title TEXT,
            company_name TEXT,
            status TEXT,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    return conn

def already_applied_naukri(conn, job_id, job_url=""):
    c = conn.cursor()
    # Only consider it applied if it was successful or skipped permanently due to complex UI
    success_statuses = ('applied-internal', 'applied-external', 'skipped-complex-ui')
    
    if job_id:
        c.execute("SELECT status FROM applied_jobs WHERE job_id = ?", (job_id,))
        res = c.fetchone()
        if res and res[0] in success_statuses:
            return True
    if job_url:
        c.execute("SELECT status FROM applied_jobs WHERE job_url = ?", (job_url,))
        res = c.fetchone()
        if res and res[0] in success_statuses:
            return True
    return False

def record_job_application_naukri(conn, job_id, job_url, job_title, company_name, status):
    try:
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO applied_jobs (job_id, job_url, job_title, company_name, status)
            VALUES (?, ?, ?, ?, ?)
        ''', (job_id, job_url, job_title, company_name, status))
        conn.commit()
    except Exception as e:
        logger.error(f"Error saving to Naukri DB: {e}")
