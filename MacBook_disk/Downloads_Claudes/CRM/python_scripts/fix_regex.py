import os
py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/scrape_emails.py'
with open(py_path, 'r') as f:
    content = f.read()

old_regex = r"EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')"
new_regex = r"EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,255}\.[a-zA-Z]{2,10}')"

content = content.replace(old_regex, new_regex)
with open(py_path, 'w') as f:
    f.write(content)
print('Updated', py_path)

countries = {
    'Bangladesh': 'enrich_emails_bd.py',
    'Indonesia': 'enrich_emails_id.py',
    'India': 'enrich_emails_in.py',
    'Pakistan': 'enrich_emails_pk.py'
}

for country, py_file_name in countries.items():
    py_path = os.path.join(r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges', country, py_file_name)
    if not os.path.exists(py_path): continue
    
    with open(py_path, 'r') as f:
        content = f.read()
        
    old_regex2 = r"EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'"
    new_regex2 = r"EMAIL_REGEX = r'[a-zA-Z0-9_.+-]{1,64}@[a-zA-Z0-9-]{1,255}\.[a-zA-Z0-9-.]{2,10}'"
    
    content = content.replace(old_regex2, new_regex2)
    with open(py_path, 'w') as f:
        f.write(content)
    print('Updated', py_path)
