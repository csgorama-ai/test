import os

countries = {
    'Bangladesh': ('enrich_emails_bd.py', 'colleges_bangladesh'),
    'Indonesia': ('enrich_emails_id.py', 'colleges_indonesia'),
    'India': ('enrich_emails_in.py', 'colleges'),
    'Pakistan': ('enrich_emails_pk.py', 'colleges_pakistan')
}

for country, (py_file_name, table) in countries.items():
    py_path = os.path.join(r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges', country, py_file_name)
    if not os.path.exists(py_path): continue
    
    with open(py_path, 'r') as f:
        content = f.read()
        
    # Add INVALID_DOMAINS check
    if 'INVALID_DOMAINS' not in content:
        content = content.replace('def fetch_email_for_college(website):', 
'''INVALID_DOMAINS = ['ilmkidunya.com', 'hamariweb.com', 'scribd.com', 'yandex.com', 'facebook.com', 'instagram.com', 'linkedin.com', 'justdial.com', 'shiksha.com']

def fetch_email_for_college(website):
    for inv in INVALID_DOMAINS:
        if inv in website.lower():
            logger.info(f"Skipping directory/social site: {website}")
            return ""
''')
    
    # Add NONE_FOUND update
    old_else = '''        else:
            logger.info(" -> No email found on homepage.")'''
    new_else = f'''        else:
            logger.info(" -> No email found on homepage. Marking as NONE_FOUND.")
            cursor.execute("UPDATE {table} SET email = 'NONE_FOUND' WHERE id = ?", (college_id,))
            conn.commit()'''
            
    content = content.replace(old_else, new_else)
    
    with open(py_path, 'w') as f:
        f.write(content)
        
    print(f'Updated {py_path}')
