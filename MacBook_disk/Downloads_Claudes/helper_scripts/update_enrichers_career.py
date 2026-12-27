import os
import glob
import re

target_files = glob.glob(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/enrich_*.py')

added_code = """
try:
    links = await page.eval_on_selector_all("a", "els => els.map(e => ({text: (e.innerText || '').toLowerCase(), href: e.href || ''}))")
    career_keywords = ['career', 'job', 'vacanc', 'apply', 'work with us', 'join our', 'karriere', 'stellen', 'emplois', 'trabajo', 'opportunit']
    for link in links:
        href = link.get('href', '')
        text = link.get('text', '')
        if href.startswith('http'):
            if any(kw in text for kw in career_keywords) or any(kw in href.lower() for kw in career_keywords):
                careers_url = href
                break
except Exception:
    pass

if careers_url:
    logger.info(f"  [+] FOUND CAREERS: {careers_url}")
"""

count = 0
for filepath in target_files:
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    original = content
    
    # 1. Initialize careers_url
    if 'emails = []' in content and 'careers_url = ""' not in content:
        content = content.replace('emails = []', 'emails = []\n    careers_url = ""')
    
    # 2. Insert careers extraction logic right after if html:
    # Look for: if html:\n            emails = extract_emails(html)
    # or similar
    if 'if html:' in content and 'FOUND CAREERS' not in content:
        # Find the exact indentation
        match = re.search(r'( +)if html:\n(\s+)emails = extract_emails\(html\)', content)
        if match:
            indent_if = match.group(1)
            indent_inside = match.group(2)
            
            # Format added_code
            formatted_added = ''.join(
                '\n' + (indent_inside + line if line.strip() else '')
                for line in added_code.split('\n')[1:-1]
            )
            
            content = content.replace(
                f'{indent_if}if html:\n{indent_inside}emails = extract_emails(html)',
                f'{indent_if}if html:\n{indent_inside}# Extract careers URL{formatted_added}\n{indent_inside}emails = extract_emails(html)'
            )
            
    # 3. Update the SQL UPDATE statement
    # from: UPDATE norway_sponsors SET website = ?, email = ? WHERE id = ?"
    # to: UPDATE norway_sponsors SET website = ?, email = ?, careers_url = ? WHERE id = ?"
    content = re.sub(
        r'UPDATE (\w+) SET website = \?, email = \? WHERE id = \?',
        r'UPDATE \1 SET website = ?, email = ?, careers_url = ? WHERE id = ?',
        content
    )
    
    # Update the parameter tuple from (website, email_str, org_id) to (website, email_str, careers_url, org_id)
    content = re.sub(
        r'\(website, email_str, org_id\)',
        r'(website, email_str, careers_url, org_id)',
        content
    )
    
    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        count += 1
        print(f"Updated: {filepath}")

print(f"Total files updated: {count}")
