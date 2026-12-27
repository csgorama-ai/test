import os

# Fix google_scraper.py
py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/google_scraper.py'
with open(py_path, 'r') as f:
    content = f.read()

# Replace pyttsx3 with winsound and print script name
if 'winsound.Beep' not in content:
    content = content.replace('import pyttsx3', 'import winsound')
    content = content.replace('engine = pyttsx3.init()', '')
    
    old_func = '''def announce_progress(count):
    engine.say(f"{count} companies have been successfully extracted and saved.")
    engine.runAndWait()'''
    new_func = '''def announce_progress(count):
    winsound.Beep(1000, 500)
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] --- Processed {count} records in {os.path.basename(__file__)} ---")'''
    
    content = content.replace(old_func, new_func)
    with open(py_path, 'w') as f:
        f.write(content)
    print(f'Updated {py_path}')

# Fix wiki_scraper.py
py_path2 = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/wiki_scraper.py'
with open(py_path2, 'r') as f:
    content2 = f.read()

if 'winsound.Beep' not in content2:
    content2 = content2.replace('import sys', 'import sys\nimport winsound')
    old_insert = '''count += 1
                except sqlite3.Error:'''
    new_insert = '''count += 1
                    if count % 25 == 0:
                        winsound.Beep(1000, 500)
                        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] --- Processed {count} records in {os.path.basename(__file__)} ---")
                except sqlite3.Error:'''
    content2 = content2.replace(old_insert, new_insert)
    with open(py_path2, 'w') as f:
        f.write(content2)
    print(f'Updated {py_path2}')
