import os

files_to_patch = [
    r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/Bangladesh/enrich_emails_bd.py',
    r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/Indonesia/enrich_emails_id.py',
    r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/enrich_emails_in.py',
    r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/Pakistan/enrich_emails_pk.py'
]

for py_path in files_to_patch:
    if not os.path.exists(py_path): continue
    
    with open(py_path, 'r') as f:
        content = f.read()
        
    old_beep = 'winsound.Beep(1000, 500)'
    new_beep = 'winsound.Beep(1000, 500)\n            logger.info(f"--- Processed {processed_count} records in {os.path.basename(__file__)} ---")'
    
    if 'logger.info(f"--- Processed' not in content:
        content = content.replace(old_beep, new_beep)
        with open(py_path, 'w') as f:
            f.write(content)
        print(f'Updated {py_path}')
