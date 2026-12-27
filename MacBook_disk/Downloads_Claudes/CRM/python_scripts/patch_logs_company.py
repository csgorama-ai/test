import os
py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/scrape_emails.py'
with open(py_path, 'r') as f:
    content = f.read()

old_beep = 'winsound.Beep(1000, 500)'
new_beep = 'winsound.Beep(1000, 500)\n            print(f"[{datetime.now().strftime(\'%Y-%m-%d %H:%M:%S\')}] --- Processed {idx} records in {os.path.basename(__file__)} --- ")'

if '--- Processed' not in content:
    content = content.replace(old_beep, new_beep)
    with open(py_path, 'w') as f:
        f.write(content)
    print(f'Updated {py_path}')
