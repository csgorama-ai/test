import os
import glob
import re

target_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM'
files = glob.glob(os.path.join(target_dir, '**', '*.py'), recursive=True)

filter_logic_old = "if not email.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.mp4', '.pdf', '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.xml', '.json', '.bmp', '.ico', '.exe', '.dll', '.zip', '.tar', '.gz')) and 'abc@abc' not in email and 'example' not in email and 'test.com' not in email and 'company.com' not in email and 'johndoe' not in email and 'janedoe' not in email and 'john.doe' not in email and 'jane.doe' not in email and not email.startswith(('artboard', 'copy', 'icon', 'logo', 'image', 'img', 'asset', 'john@', 'jane@', 'you@', 'your@', 'name@')) and len(email.split('@')[0]) > 1:"
filter_logic_new = """if not email.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.mp4', '.pdf', '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.xml', '.json', '.bmp', '.ico', '.exe', '.dll', '.zip', '.tar', '.gz')) and 'abc@abc' not in email and 'example' not in email and 'test.com' not in email and 'company.com' not in email and 'johndoe' not in email and 'janedoe' not in email and 'john.doe' not in email and 'jane.doe' not in email and not email.startswith(('artboard', 'copy', 'icon', 'logo', 'image', 'img', 'asset', 'john@', 'jane@', 'you@', 'your@', 'name@')) and len(email.split('@')[0]) > 1:"""

updated_count = 0

for file_path in files:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        if filter_logic_old in content:
            content = content.replace(filter_logic_old, filter_logic_new)
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f'Updated {file_path}')
            updated_count += 1
            
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

print(f"Total files updated: {updated_count}")
