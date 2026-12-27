import os
import concurrent.futures

py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/scrape_emails.py'
with open(py_path, 'r') as f:
    content = f.read()

old_block = '''        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(requests.get, url, headers=headers, timeout=10)
                response = future.result(timeout=15)
                
            if response.status_code != 200:
                continue'''

new_block = '''        try:
            executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            future = executor.submit(requests.get, url, headers=headers, timeout=10)
            
            try:
                response = future.result(timeout=15)
            except concurrent.futures.TimeoutError:
                executor.shutdown(wait=False, cancel_futures=True)
                raise Exception("Thread execution timed out after 15 seconds")
                
            if response.status_code != 200:
                continue'''

if 'wait=False' not in content:
    content = content.replace(old_block, new_block)
    with open(py_path, 'w') as f:
        f.write(content)
    print('Updated scrape_emails.py')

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
        
    old_try = '''    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(urllib.request.urlopen, req, timeout=15, context=ctx)
            response = future.result(timeout=18)
            
        with response:'''
        
    new_try = '''    try:
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(urllib.request.urlopen, req, timeout=15, context=ctx)
        
        try:
            response = future.result(timeout=18)
        except concurrent.futures.TimeoutError:
            executor.shutdown(wait=False, cancel_futures=True)
            raise Exception("Thread execution timed out after 18 seconds")
            
        with response:'''
        
    if 'wait=False' not in content:
        content = content.replace(old_try, new_try)
        with open(py_path, 'w') as f:
            f.write(content)
        print(f'Updated {py_path}')
