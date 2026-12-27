import os
import glob

target_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM'
files = glob.glob(os.path.join(target_dir, '**', '*.py'), recursive=True)

old_scrape_logic = "import sys
                crm_root = r'/Users/sandeepjain/Downloads/Claudes/CRM'
                if crm_root not in sys.path:
                    sys.path.append(crm_root)
                from email_intelligence import is_valid_real_email
                if is_valid_real_email(email):"

new_scrape_logic = """import sys
                crm_root = r'/Users/sandeepjain/Downloads/Claudes/CRM'
                if crm_root not in sys.path:
                    sys.path.append(crm_root)
                from email_intelligence import is_valid_real_email
                if is_valid_real_email(email):"""

updated_count = 0

for file_path in files:
    try:
        # Ignore our patch scripts and the intelligence library itself
        if 'patch_' in file_path or 'email_intelligence' in file_path:
            continue
            
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        modified = False
        
        # 1. Update scrape_emails.py style scripts
        if old_scrape_logic in content:
            content = content.replace(old_scrape_logic, new_scrape_logic)
            modified = True
            
        # 2. Update enrich_emails_bd.py style scripts
        if "def is_real_email(email: str) -> bool:" in content and "email_intelligence" not in content:
            injection = """def is_real_email(email: str) -> bool:
    import sys
    crm_root = r'/Users/sandeepjain/Downloads/Claudes/CRM'
    if crm_root not in sys.path:
        sys.path.append(crm_root)
    from email_intelligence import is_valid_real_email
    
    if not is_valid_real_email(email):
        return False
"""
            content = content.replace("def is_real_email(email: str) -> bool:", injection)
            modified = True

        if modified:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f'Refactored {file_path} to use email_intelligence')
            updated_count += 1
            
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

print(f"Total scripts refactored: {updated_count}")
