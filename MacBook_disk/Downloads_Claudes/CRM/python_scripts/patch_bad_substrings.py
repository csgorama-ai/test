import os
import glob
import re

target_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM'
files = glob.glob(os.path.join(target_dir, '**', '*.py'), recursive=True)

old_bad = r"BAD_SUBSTRINGS = \["
new_bad = """BAD_SUBSTRINGS = [
    'example', 'yourname', 'youremail', 'user@', 'email@',
    '@2x.', '@3x.', 'abc@abc', 'artboard', 'copy-', 'icon-', 'logo-', 'image-', 'asset-',
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.mp4', '.pdf', '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.xml', '.json', '.bmp', '.ico', '.exe', '.dll', '.zip', '.tar', '.gz',
    'sentry', 'wixpress', 'domain.com', 'test@', 'noreply@no',"""

updated_count = 0

for file_path in files:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        if 'BAD_SUBSTRINGS = [' in content and "'artboard'" not in content:
            # find where BAD_SUBSTRINGS ends and replace the whole block
            start = content.find('BAD_SUBSTRINGS = [')
            end = content.find(', 'john@', 'jane@', 'johndoe', 'janedoe', 'john.doe', 'jane.doe', 'you@', 'your@', 'name@', 'company.com']', start)
            
            content = content[:start] + new_bad + content[end:]
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f'Updated {file_path}')
            updated_count += 1
            
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

print(f"Total BAD_SUBSTRINGS files updated: {updated_count}")
