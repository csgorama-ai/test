import os, shutil

# Source script to copy/modify
src_script = r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/Pakistan/enrich_emails_pk.py'
with open(src_script, 'r') as f:
    template = f.read()

countries = {
    'Bangladesh': ('colleges_bangladesh.db', 'colleges_bangladesh', 'bd'),
    'Indonesia': ('colleges_indonesia.db', 'colleges_indonesia', 'id'),
    'India': ('faculty_emails.db', 'colleges', 'in') # India DB has 'colleges' table
}

for country, (db_file, table, ext) in countries.items():
    # Write Python script
    py_dir = os.path.join(r'/Users/sandeepjain/Downloads/Claudes/CRM/Colleges', country)
    py_file = os.path.join(py_dir, f'enrich_emails_{ext}.py')
    
    # Modify template
    content = template.replace('colleges_pakistan.db', db_file)
    content = content.replace('colleges_pakistan', table)
    
    with open(py_file, 'w') as f:
        f.write(content)
    print(f'Created {py_file}')

    # Write Batch file
    bat_dir = os.path.join(r'/Users/sandeepjain/Downloads/Claudes/CRM/Launchers', f'{country} College')
    os.makedirs(bat_dir, exist_ok=True)
    bat_file = os.path.join(bat_dir, f'01_Scrape_College_Emails_{country}.bat')
    
    bat_content = f'''@echo off
title Get {country} College Emails
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM//Colleges//{country}"

echo =================================================
echo   Auto-Discovering {country} College Emails
echo =================================================
echo.
echo Scanning college websites to find official email addresses...
echo.

python enrich_emails_{ext}.py --limit 100

echo.
pause
'''
    with open(bat_file, 'w') as f:
        f.write(bat_content)
    print(f'Created {bat_file}')
