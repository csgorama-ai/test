import os
import re

files_to_update = [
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

for filepath in files_to_update:
    if not os.path.exists(filepath):
        print(f"Skipping (not found): {filepath}")
        continue

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    # Replace DAILY_LIMIT / daily_limit 290 -> 580
    content = re.sub(r'\bDAILY_LIMIT\s*=\s*290\b', 'DAILY_LIMIT = 580', content)
    content = re.sub(r'\b("daily_limit"\s*:\s*)290\b', r'\1 580', content)
    content = re.sub(r"\b('daily_limit'\s*:\s*)290\b", r"\1 580", content)
    content = re.sub(r'\bdaily_limit\s*=\s*290\b', 'daily_limit = 580', content)

    # Double cycle limit 580 -> 1160 where applicable
    content = re.sub(r'\bCYCLE_LIMIT\s*=\s*580\b', 'CYCLE_LIMIT = 1160', content)
    content = re.sub(r'\b("cycle_limit"\s*:\s*)580\b', r'\1 1160', content)
    content = re.sub(r"\b('cycle_limit'\s*:\s*)580\b", r"\1 1160", content)

    # Replace hardcoded 290 references in strings or comments
    content = content.replace("290/day", "580/day")
    content = content.replace("290 Daily", "580 Daily")
    content = content.replace("remaining_today\", 290)", "remaining_today\", 580)")
    content = content.replace("daily_limit\", 290)", "daily_limit\", 580)")

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Successfully updated limits in: {filepath}")
    else:
        print(f"No changes required for: {filepath}")
