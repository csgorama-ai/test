import os
import sys

# Encoding and console safety for Windows
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        h_stdin = kernel32.GetStdHandle(-10)
        if h_stdin and h_stdin != -1:
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(h_stdin, ctypes.byref(mode)):
                new_mode = (mode.value & ~0x0040) | 0x0080
                kernel32.SetConsoleMode(h_stdin, new_mode)
    except Exception:
        pass

import time
import sqlite3
import json
import random
import argparse
import urllib.parse
import re
import openpyxl

# Fix urllib3 compatibility if needed
import urllib3.response
if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
    urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
    urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException

# Import central Brevo tracker
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
try:
    import brevo_tracker
except ImportError:
    brevo_tracker = None

# Base directory setup
BASE_DIR = r"/Users/sandeepjain/Downloads/Claudes/VITInternships"
STUDENTS_DIR = os.path.join(BASE_DIR, "Students")
EXCEL_PATH = os.path.join(STUDENTS_DIR, "Students1.xlsx")
DB_PATH = os.path.join(STUDENTS_DIR, "vit_students_outreach.db")
MAIL_CONFIG_PATH = r"/Users/sandeepjain/Downloads/Claudes/Brevo/College_Only/placementhubsupport@gmail.com/mail_config.json"

# Campaign details
SUBJECT = "Internship Selection Process – Candidate Information & Availability Form - PlacementHub"
DAILY_LIMIT = 290
OWNER_EMAIL = "sandeepjain200019@gmail.com"
MONITOR_EMAIL = "csgorama@gmail.com"

# Delays and batching
RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 5
BATCH_SIZE = 15
BREAK_MIN = 30
BREAK_MAX = 60

def speak(text: str) -> None:
    """Audio notification using Windows PowerShell SpeechSynthesizer."""
    if sys.platform == "win32":
        try:
            safe_text = text.replace("'", "''")
            cmd = f"powershell -c \"Add-Type –AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe_text}')\""
            os.system(cmd)
        except Exception:
            pass

def load_brevo_config() -> dict:
    """Loads Brevo API key and sender credentials from College_Only mail_config.json."""
    if not os.path.exists(MAIL_CONFIG_PATH):
        raise FileNotFoundError(f"Brevo mail config not found at: {MAIL_CONFIG_PATH}")
    
    with open(MAIL_CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    brevo = data.get("brevo", {})
    api_key = brevo.get("api_key", "").strip()
    sender = brevo.get("sender", {})
    sender_email = sender.get("email", "").strip()
    sender_name = sender.get("name", "Placement Hub").strip()
    
    if not api_key:
        raise ValueError("API key missing in mail_config.json")
    if not sender_email:
        raise ValueError("Sender email missing in mail_config.json")
        
    return {
        "api_key": api_key,
        "sender_email": sender_email,
        "sender_name": sender_name
    }

def make_brevo_api(config: dict) -> sib_api_v3_sdk.TransactionalEmailsApi:
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key['api-key'] = config['api_key']
    return sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

def init_db():
    """Initializes local SQLite tracking database."""
    os.makedirs(STUDENTS_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sr_no TEXT,
            reg_no TEXT,
            student_name TEXT,
            organization TEXT,
            program TEXT,
            year_of_passing TEXT,
            mobile_number TEXT,
            organization_email TEXT UNIQUE
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            email TEXT,
            student_name TEXT,
            sender_email TEXT,
            subject TEXT,
            status TEXT,
            sent_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            message_id TEXT,
            error_message TEXT,
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)
    conn.commit()
    conn.close()

def sync_excel_to_db():
    """Reads Students1.xlsx and syncs students into SQLite database."""
    if not os.path.exists(EXCEL_PATH):
        raise FileNotFoundError(f"Students Excel file not found at: {EXCEL_PATH}")
        
    wb = openpyxl.load_workbook(EXCEL_PATH)
    sheet = wb.active
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    added_count = 0
    for row in range(2, sheet.max_row + 1):
        sr_no = str(sheet.cell(row, 1).value or "").strip()
        reg_no = str(sheet.cell(row, 2).value or "").strip()
        student_name = str(sheet.cell(row, 3).value or "").strip()
        organization = str(sheet.cell(row, 4).value or "").strip()
        program = str(sheet.cell(row, 5).value or "").strip()
        year_of_passing = str(sheet.cell(row, 6).value or "").strip()
        mobile_number = str(sheet.cell(row, 15).value or "").strip()
        org_email = str(sheet.cell(row, 17).value or "").strip().lower()
        
        if org_email and "@" in org_email:
            try:
                cursor.execute("""
                    INSERT OR IGNORE INTO students 
                    (sr_no, reg_no, student_name, organization, program, year_of_passing, mobile_number, organization_email)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (sr_no, reg_no, student_name, organization, program, year_of_passing, mobile_number, org_email))
                if cursor.rowcount > 0:
                    added_count += 1
            except Exception as e:
                pass
                
    conn.commit()
    conn.close()
    return added_count

def build_email_body(student_name: str) -> str:
    """Formats student salutation and returns plain text email content."""
    formatted_name = student_name.strip().title() if student_name else "Candidate"
    
    body = f"""Dear {formatted_name},

Your candidature for the internship has been forwarded by your Institute Placement Team for consideration. As the next step in the selection process, please complete the Internship Candidate Information & Availability Form using the link below. 

The form requires information regarding your availability to work from the office, planned internship dates, academic commitments, and your acknowledgement of the interview process and pre-interview technical assignment. Please read all instructions carefully and provide accurate information before submitting the form.   
Form Link:   https://forms.gle/MHQoN17X5g36e5fA7

Regards,
Placement Hub
sandeep.jain@placementhub.online"""
    return body

def build_html_body(student_name: str) -> str:
    text_body = build_email_body(student_name)
    html_lines = []
    for line in text_body.split("\n"):
        if line.startswith("Form Link:"):
            url = "https://forms.gle/MHQoN17X5g36e5fA7"
            html_lines.append(f'<strong>Form Link:</strong> <a href="{url}" style="color: #0000ee;">{url}</a><br>')
        elif line.strip() == "":
            html_lines.append('<br>')
        else:
            html_lines.append(f'{line}<br>')
    return "".join(html_lines)

def get_unsent_students() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT s.* FROM students s
        LEFT JOIN email_deliveries d ON s.id = d.student_id AND d.status = 'sent'
        WHERE d.id IS NULL
        ORDER BY s.id ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def record_delivery(student_id: int, email: str, student_name: str, sender_email: str, subject: str, status: str, message_id: str = None, error_msg: str = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO email_deliveries 
        (student_id, email, student_name, sender_email, subject, status, message_id, error_message)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (student_id, email, student_name, sender_email, subject, status, message_id, error_msg))
    conn.commit()
    conn.close()

def send_single_email(api: sib_api_v3_sdk.TransactionalEmailsApi, config: dict, student: dict, is_dry_run: bool = False, bcc_email: str = None) -> bool:
    recipient_email = OWNER_EMAIL if is_dry_run else student['organization_email']
    recipient_name = student['student_name'].strip().title() if student.get('student_name') else "Candidate"
    
    html_content = build_html_body(student['student_name'])
    text_content = build_email_body(student['student_name'])
    
    bcc_list = [{"email": bcc_email}] if bcc_email and not is_dry_run else None
    
    send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
        to=[{"email": recipient_email, "name": recipient_name}],
        sender={"name": config['sender_name'], "email": config['sender_email']},
        subject=SUBJECT,
        html_content=html_content,
        text_content=text_content,
        bcc=bcc_list
    )
    
    try:
        api_response = api.send_transac_email(send_smtp_email)
        msg_id = getattr(api_response, 'message_id', str(api_response))
        
        if not is_dry_run:
            record_delivery(student['id'], student['organization_email'], student['student_name'], config['sender_email'], SUBJECT, 'sent', message_id=msg_id)
            if brevo_tracker:
                brevo_tracker.record_success(config['sender_email'])
        bcc_info = f" (BCC: {bcc_email})" if bcc_list else ""
        print(f"  [SUCCESS] Email sent to {recipient_email}{bcc_info} (MsgID: {msg_id[:30]}...)")
        return True
    except ApiException as e:
        error_str = f"ApiException: {e}"
        print(f"  [ERROR] Failed to send email to {recipient_email}: {e}")
        if not is_dry_run:
            record_delivery(student['id'], student['organization_email'], student['student_name'], config['sender_email'], SUBJECT, 'failed', error_msg=error_str)
            if brevo_tracker:
                brevo_tracker.record_failure(config['sender_email'])
        return False
    except Exception as e:
        error_str = f"Exception: {e}"
        print(f"  [ERROR] Exception sending email to {recipient_email}: {e}")
        if not is_dry_run:
            record_delivery(student['id'], student['organization_email'], student['student_name'], config['sender_email'], SUBJECT, 'failed', error_msg=error_str)
            if brevo_tracker:
                brevo_tracker.record_failure(config['sender_email'])
        return False

def main():
    parser = argparse.ArgumentParser(description="VIT Internship Student Outreach Email Sender via Brevo")
    parser.add_argument("--dry-run", action="store_true", help="Send a single test email to the owner email.")
    args = parser.parse_args()
    
    print("=" * 65)
    print("       VIT INTERNSHIP SELECTION FORM EMAIL AUTOMATION")
    print("=" * 65)
    
    # Initialize DB & Sync Excel
    init_db()
    sync_excel_to_db()
    
    # Load Brevo Config
    try:
        config = load_brevo_config()
    except Exception as e:
        print(f"[CRITICAL ERROR] {e}")
        speak("Error: Brevo configuration could not be loaded.")
        sys.exit(1)
        
    sender_email = config['sender_email']
    print(f"  Sender Account : {config['sender_name']} <{sender_email}>")
    
    # Check Central Brevo Tracker Status
    sent_today = 0
    if brevo_tracker:
        status = brevo_tracker.get_status(sender_email)
        sent_today = status.get('sent_today', 0)
        
    remaining_today = max(0, DAILY_LIMIT - sent_today)
    print(f"  Daily Cap      : {DAILY_LIMIT} emails/day")
    print(f"  Sent Today     : {sent_today} / {DAILY_LIMIT}")
    print(f"  Remaining      : {remaining_today} emails")
    print("-" * 65)
    
    if remaining_today <= 0 and not args.dry_run:
        print("[LIMIT REACHED] Daily Brevo quota for this account is exhausted for today.")
        speak("Daily limit reached for Brevo account.")
        sys.exit(0)
        
    api = make_brevo_api(config)
    unsent = get_unsent_students()
    
    print(f"  Total Unsent Candidates in Database: {len(unsent)}")
    print("-" * 65)
    
    if args.dry_run:
        print("\n[DRY RUN MODE] Sending single test email to owner:", OWNER_EMAIL)
        speak("Starting dry run email test.")
        test_student = unsent[0] if unsent else {
            'id': 0, 'organization_email': OWNER_EMAIL, 'student_name': 'Test Student'
        }
        send_single_email(api, config, test_student, is_dry_run=True, bcc_email=None)
        print("Dry run complete.")
        speak("Dry run completed successfully.")
        return

    if not unsent:
        print("[COMPLETE] All candidates in Students1.xlsx have already received outreach emails!")
        speak("All candidate emails have already been sent.")
        return

    # Target slice based on daily remaining limit
    target_list = unsent[:remaining_today]
    print(f"  Starting batch run for {len(target_list)} candidates...")
    speak(f"Starting VIT Internship outreach campaign for {len(target_list)} candidates.")
    
    sent_count = 0
    failed_count = 0
    monitor_bcc_sent = False  # Track so BCC is sent ONLY on the first email of the run
    
    for idx, student in enumerate(target_list, 1):
        s_name = student['student_name'].strip().title()
        s_email = student['organization_email']
        
        # Only BCC monitor email on the very first successful email send of the campaign run
        bcc_to_use = MONITOR_EMAIL if not monitor_bcc_sent else None
        
        print(f"\n[{idx}/{len(target_list)}] Sending to: {s_name} <{s_email}>")
        
        success = send_single_email(api, config, student, is_dry_run=False, bcc_email=bcc_to_use)
        if success:
            sent_count += 1
            sent_today += 1
            remaining_today -= 1
            if bcc_to_use:
                monitor_bcc_sent = True
        else:
            failed_count += 1
            
        # Check batch break
        if idx < len(target_list):
            if idx % BATCH_SIZE == 0:
                break_sec = random.randint(BREAK_MIN, BREAK_MAX)
                print(f"\n  [BATCH BREAK] Sent {idx} emails. Taking a {break_sec} seconds break...")
                speak(f"Batch break of {break_sec} seconds.")
                time.sleep(break_sec)
            else:
                delay_sec = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)
                print(f"  [WAIT] Sleeping {delay_sec}s...")
                time.sleep(delay_sec)

    print("\n" + "=" * 65)
    print(f" [RUN COMPLETE] Successfully Sent: {sent_count} | Failed: {failed_count}")
    print(f" Today's Total Brevo Usage for {sender_email}: {sent_today}/{DAILY_LIMIT}")
    print("=" * 65)
    
    speak(f"Campaign complete. Successfully sent {sent_count} emails.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[USER CANCELLED] Script interrupted by user.")
        speak("Execution cancelled by user.")
        sys.exit(1)
