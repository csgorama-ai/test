import os
import glob
import re

target_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM'
files = glob.glob(os.path.join(target_dir, '**', '*.py'), recursive=True)

deobfuscate_logic = """
    # De-obfuscate hidden emails
    import re as _re
    {var} = _re.sub(r'\s*\[\s*at\s*\]\s*', '@', {var}, flags=_re.IGNORECASE)
    {var} = _re.sub(r'\s*\(\s*at\s*\)\s*', '@', {var}, flags=_re.IGNORECASE)
    {var} = _re.sub(r'\s*\[\s*dot\s*\]\s*', '.', {var}, flags=_re.IGNORECASE)
    {var} = _re.sub(r'\s*\(\s*dot\s*\)\s*', '.', {var}, flags=_re.IGNORECASE)
"""

updated_count = 0

for file_path in files:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        # Check if already patched
        if 'De-obfuscate hidden emails' in content or 'De-obfuscate emails' in content:
            continue
            
        modified = False
        
        # Pattern 1: extract_email_from_html(html_content: str) -> str:
        if 'def extract_email_from_html(html_content: str) -> str:' in content:
            target = '    raw_matches = re.findall(EMAIL_REGEX, html_content)'
            if target in content:
                replacement = deobfuscate_logic.format(var='html_content') + target
                content = content.replace(target, replacement)
                modified = True
                
        # Pattern 2: def extract_emails_from_text(text):
        if 'def extract_emails_from_text(text):' in content and not modified:
            target = '    return set(EMAIL_REGEX.findall(text))'
            if target in content:
                replacement = deobfuscate_logic.format(var='text') + target
                content = content.replace(target, replacement)
                modified = True
                
        # Pattern 3: def extract_emails_from_html(html_content):
        if 'def extract_emails_from_html(html_content):' in content and not modified:
            target = '    raw_matches = re.findall(EMAIL_REGEX, html_content)'
            if target in content:
                replacement = deobfuscate_logic.format(var='html_content') + target
                content = content.replace(target, replacement)
                modified = True

        if modified:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f'Updated {file_path}')
            updated_count += 1
            
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

print(f"Total files updated: {updated_count}")
