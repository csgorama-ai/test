import os
import re

files_to_fix = [
    r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/send_h1b_emails.py",
    r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/send_uk_emails.py",
    r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/send_netherlands_emails.py",
    r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/staffing/brevo_mail.py",
    r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/staffing/staffing_sender.py",
    r"/Users/sandeepjain/Downloads/Claudes/Whatsapp/brevo_email_sender.py",
    r"/Users/sandeepjain/Downloads/Claudes/Brevo/check_brevo_usage.py",
    r"/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper/campaign_email_sender.py",
    r"/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper/config/campaign_config.json",
    r"/Users/sandeepjain/Downloads/Claudes/00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat",
    r"/Users/sandeepjain/Downloads/Claudes/update_cat3_menu.py"
]

for filepath in files_to_fix:
    if not os.path.exists(filepath):
        print(f"Skipping (not found): {filepath}")
        continue

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    # 1. Reset DAILY_LIMIT / daily_limit per account back to 290
    content = re.sub(r'\bDAILY_LIMIT\s*=\s*580\b', 'DAILY_LIMIT = 290', content)
    content = re.sub(r'\b("daily_limit"\s*:\s*)580\b', r'\1 290', content)
    content = re.sub(r"\b('daily_limit'\s*:\s*)580\b", r"\1 290", content)
    content = re.sub(r'\bdaily_limit\s*=\s*580\b', 'daily_limit = 290', content)

    # 2. Reset CYCLE_LIMIT / cycle_limit per run to 580
    content = re.sub(r'\bCYCLE_LIMIT\s*=\s*1160\b', 'CYCLE_LIMIT = 580', content)
    content = re.sub(r'\b("cycle_limit"\s*:\s*)1160\b', r'\1 580', content)
    content = re.sub(r"\b('cycle_limit'\s*:\s*)1160\b", r"\1 580", content)

    # 3. Replace strings / comments
    content = content.replace("580/day", "290/day")
    content = content.replace("remaining_today\", 580)", "remaining_today\", 290)")
    content = content.replace("daily_limit\", 580)", "daily_limit\", 290)")
    content = content.replace("(290/day)", "(290/day)") # safety check

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Successfully corrected limits in: {filepath}")
    else:
        print(f"No changes required for: {filepath}")
