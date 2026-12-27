import os
import glob
import sqlite3
import sys
import re

sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Jobs")
from email_validator_helper import is_valid_contact_email

# 1. Update all 22 enrich_*.py files to use the updated is_valid_contact_email logic
enrich_files = glob.glob(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/enrich_*.py")
print(f"Found {len(enrich_files)} enricher files to update.", flush=True)

for fpath in enrich_files:
    with open(fpath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    # Add sys.path and import at top if missing
    if "from email_validator_helper import is_valid_contact_email" not in content:
        import_stmt = "import sys\nsys.path.append(r'/Users/sandeepjain/Downloads/Claudes/Jobs')\ntry:\n    from email_validator_helper import is_valid_contact_email\nexcept ImportError:\n    pass\n"
        content = import_stmt + content

    # Replace local definition of is_valid_contact_email if present
    if "def is_valid_contact_email(" in content:
        # Find start and end of function definition
        start = content.find("def is_valid_contact_email(")
        if start != -1:
            end = content.find("def extract_emails(", start)
            if end != -1:
                content = content[:start] + "# Uses central email_validator_helper module\n\n" + content[end:]

    if content != original:
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Updated enricher script: {os.path.basename(fpath)}", flush=True)

print("\n--- Cleaning up existing dummy/placeholder emails in all 22 databases ---", flush=True)

db_files = glob.glob(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/data/*.db")
cleaned_emails_count = 0
cleaned_sponsors_count = 0

for db_path in db_files:
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cursor.fetchall()]
        
        db_name = os.path.basename(db_path)
        
        # 1. Clean company_emails table
        if 'company_emails' in tables:
            cursor.execute("SELECT id, email FROM company_emails WHERE email IS NOT NULL AND email != ''")
            rows = cursor.fetchall()
            bad_ids = []
            for row_id, em in rows:
                em_list = [e.strip() for e in em.split(',') if e.strip()]
                valid_list = [e for e in em_list if is_valid_contact_email(e)]
                if not valid_list:
                    bad_ids.append((row_id,))
            
            if bad_ids:
                cursor.executemany("DELETE FROM company_emails WHERE id = ?", bad_ids)
                cleaned_emails_count += len(bad_ids)
                print(f"  [{db_name}] Deleted {len(bad_ids)} dummy rows from company_emails", flush=True)
        
        # 2. Clean sponsor/employer tables
        target_table = None
        for t in tables:
            if t.endswith('_sponsors') or t == 'h1b_employers' or t == 'canada_sponsors' or t == 'employers':
                target_table = t
                break
                
        if target_table:
            cursor.execute(f"PRAGMA table_info({target_table})")
            cols = [c[1] for c in cursor.fetchall()]
            if 'email' in cols:
                cursor.execute(f"SELECT id, email FROM {target_table} WHERE email IS NOT NULL AND email != '' AND email != 'NOT_FOUND'")
                rows = cursor.fetchall()
                bad_updates = []
                for row_id, em in rows:
                    em_list = [e.strip() for e in em.split(',') if e.strip()]
                    valid_list = [e for e in em_list if is_valid_contact_email(e)]
                    if not valid_list:
                        bad_updates.append((row_id,))
                    elif len(valid_list) < len(em_list):
                        new_str = ", ".join(valid_list)
                        cursor.execute(f"UPDATE {target_table} SET email = ? WHERE id = ?", (new_str, row_id))
                
                if bad_updates:
                    cursor.executemany(f"UPDATE {target_table} SET email = NULL WHERE id = ?", bad_updates)
                    cleaned_sponsors_count += len(bad_updates)
                    print(f"  [{db_name}] Reset {len(bad_updates)} dummy emails in {target_table}", flush=True)
                    
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error processing {db_path}: {e}", flush=True)

print(f"\nCleanup Complete!", flush=True)
print(f"Total dummy rows deleted from company_emails: {cleaned_emails_count}", flush=True)
print(f"Total dummy email records reset in sponsor tables: {cleaned_sponsors_count}", flush=True)
