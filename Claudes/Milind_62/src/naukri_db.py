import sqlite3
import os
CLAUDES_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # parent of this project: E:\Claudes on Windows, /Volumes/Seagate/Claudes on Mac
import logging

logger = logging.getLogger(__name__)

DB_PATH = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "naukri_jobs.db"))

def init_naukri_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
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
    c.execute('''
        CREATE TABLE IF NOT EXISTS naukri_pagination_state (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query_key TEXT UNIQUE,
            current_page INTEGER DEFAULT 1,
            last_processed_page INTEGER DEFAULT 0,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    c.execute('''
        CREATE TABLE IF NOT EXISTS naukri_cycle_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            local_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            jobs_processed INTEGER DEFAULT 0,
            applied INTEGER DEFAULT 0,
            skipped INTEGER DEFAULT 0,
            failed INTEGER DEFAULT 0,
            duration_seconds INTEGER
        )
    ''')
    cols = [r[1] for r in c.execute("PRAGMA table_info(naukri_cycle_results)").fetchall()]
    if "duration_seconds" not in cols:
        c.execute("ALTER TABLE naukri_cycle_results ADD COLUMN duration_seconds INTEGER")
        conn.commit()
    if "qa_json" not in cols:
        c.execute("ALTER TABLE naukri_cycle_results ADD COLUMN qa_json TEXT")
        conn.commit()

    return conn

def already_applied_naukri(conn, job_id, job_url=""):
    """True if we already applied OR already decided/skipped this job (avoid reopening the same JD)."""
    c = conn.cursor()
    # Any prior decision counts — reopen loops (e.g. company-limit skips) were showing the same screen repeatedly.
    decided_statuses = (
        'applied-internal', 'applied-external', 'skipped-complex-ui', 'already-applied-ui',
        'skipped-external', 'skipped-unsuitable', 'skipped-company-limit', 'skipped-duplicate',
        'skipped-no-button', 'failed-naukri-error', 'skipped-location',
    )

    if job_id:
        c.execute("SELECT status FROM applied_jobs WHERE job_id = ?", (job_id,))
        res = c.fetchone()
        if res and res[0] in decided_statuses:
            return True
    if job_url:
        c.execute("SELECT status FROM applied_jobs WHERE job_url = ?", (job_url,))
        res = c.fetchone()
        if res and res[0] in decided_statuses:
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

        if status and status.startswith("applied"):
            try:
                import sqlite3, os
                db_path = os.path.join(CLAUDES_ROOT, "CRM", "Configs", "common_exclusions.db")
                if os.path.exists(db_path) and company_name and company_name.strip() not in ["Unknown Company", "Unknown", ""]:
                    with sqlite3.connect(db_path) as c_conn:
                        c_conn.execute("INSERT INTO company_apply_counts (company_name, apply_count) VALUES (?, 1) ON CONFLICT(company_name) DO UPDATE SET apply_count=apply_count+1", (company_name.strip(),))
                        c_conn.commit()
            except Exception as ex:
                pass

    except Exception as e:
        logger.error(f"Error saving to Naukri DB: {e}")

def get_naukri_target_page(conn, query_key="default"):
    """
    Return the next search-results page number to process (1-based) for query_key.
    Like LinkedIn's get_next_page.
    """
    try:
        c = conn.cursor()
        c.execute("SELECT current_page FROM naukri_pagination_state WHERE query_key = ?", (query_key,))
        row = c.fetchone()
        if row and row[0] is not None:
            return max(1, int(row[0]))
        c.execute('''
            INSERT OR IGNORE INTO naukri_pagination_state (query_key, current_page, last_processed_page)
            VALUES (?, 1, 0)
        ''', (query_key,))
        conn.commit()
        return 1
    except Exception as e:
        logger.warning(f"get_naukri_target_page DB error: {e}")
        return 1

def advance_naukri_page(conn, query_key="default", max_page=100):
    """
    Increment the stored page counter after processing a page. Wraps at max_page.
    Like LinkedIn's advance_page.
    """
    try:
        current = get_naukri_target_page(conn, query_key)
        next_p = (current % max_page) + 1
        c = conn.cursor()
        c.execute('''
            INSERT INTO naukri_pagination_state (query_key, current_page, last_processed_page, last_updated)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(query_key) DO UPDATE SET
                current_page = excluded.current_page,
                last_processed_page = excluded.last_processed_page,
                last_updated = CURRENT_TIMESTAMP
        ''', (query_key, next_p, current))
        conn.commit()
        logger.info(f"💾 Naukri Pagination: Page {current} processed for '{query_key}' -> Next run will start on Page {next_p}")
        return next_p
    except Exception as e:
        logger.warning(f"advance_naukri_page DB error: {e}")
        return current + 1

def save_naukri_page(conn, query_key="default", page_num=1):
    """Explicitly set current page for a query."""
    try:
        c = conn.cursor()
        c.execute('''
            INSERT INTO naukri_pagination_state (query_key, current_page, last_processed_page, last_updated)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(query_key) DO UPDATE SET
                current_page = excluded.current_page,
                last_processed_page = excluded.last_processed_page,
                last_updated = CURRENT_TIMESTAMP
        ''', (query_key, page_num, max(0, page_num - 1)))
        conn.commit()
    except Exception as e:
        logger.warning(f"save_naukri_page DB error: {e}")

def reset_naukri_page(conn, query_key="default"):
    """Reset query pagination back to page 1."""
    save_naukri_page(conn, query_key=query_key, page_num=1)

def get_all_naukri_pagination_states(conn):
    """Retrieve all query pagination states."""
    try:
        c = conn.cursor()
        c.execute("SELECT query_key, current_page, last_processed_page, last_updated FROM naukri_pagination_state")
        return c.fetchall()
    except Exception as e:
        logger.warning(f"get_all_naukri_pagination_states DB error: {e}")
        return []


def record_cycle_result_naukri(conn, jobs_processed, applied, skipped, failed, duration_seconds=None, qa_pairs=None):
    try:
        import json
        from datetime import datetime
        # SQLite CURRENT_TIMESTAMP is UTC; store real local wall-clock time.
        local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c = conn.cursor()
        c.execute('''
            INSERT INTO naukri_cycle_results
                (local_time, jobs_processed, applied, skipped, failed, duration_seconds, qa_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (local_time, jobs_processed, applied, skipped, failed, duration_seconds,
              json.dumps(qa_pairs or [], ensure_ascii=False)))
        conn.commit()
    except Exception as e:
        logger.error(f"Error saving to Naukri cycle DB: {e}")
