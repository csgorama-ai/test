import os
import re
import sys
import time
import sqlite3
import urllib.parse
import subprocess
import pandas as pd
from playwright.sync_api import sync_playwright

def speak(text):
    """Uses Windows PowerShell Text-to-Speech to make voice announcements."""
    print(f"[Voice] Announcement: {text}")
    escaped_text = text.replace("'", "''")
    ps_command = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{escaped_text}')"
    try:
        # Run PowerShell asynchronously in the background so it doesn't freeze the script
        subprocess.Popen(["powershell", "-Command", ps_command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[Voice Error] Could not announce: {e}")

# Configuration
EXCEL_FILE = "Internship - PlacementHub - EdTech SaaS.xlsx"
DB_FILE = "iic_whatsapp_tracker.db"
USER_DATA_DIR = os.path.join(os.getcwd(), "user_data")
PERSONALIZE = False  # Changed to False since we don't have their names from the CSV/TXT
RANDOM_DELAY_MIN = 30  # Minimum delay between individual messages in seconds
RANDOM_DELAY_MAX = 75  # Maximum delay between individual messages in seconds

BATCH_SIZE = 10        # Number of messages to send in one batch before a long break
LONG_BREAK_MIN = 300   # Min break duration in seconds (5 minutes)
LONG_BREAK_MAX = 480   # Max break duration in seconds (8 minutes)
TOTAL_LIMIT = 50       # Total messages to send in a single run (to prevent running indefinitely)

# Message Template
MESSAGE_TEMPLATE = """We have received your application via Google Forms which was shared on LinkedIn 
We will get back to you soon
Team PlacementHub"""

def init_db():
    """Initializes the SQLite database and candidates table."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            username TEXT,
            name TEXT,
            mobile_raw TEXT,
            mobile_formatted TEXT UNIQUE,
            status TEXT DEFAULT 'pending',
            sent_time TEXT,
            error_message TEXT
        )
    """)
    conn.commit()
    conn.close()
    print(f"[DB] Initialized database: {DB_FILE}")

def clean_phone(phone_val):
    """Sanitizes and formats phone numbers for WhatsApp Web."""
    if pd.isna(phone_val):
        return None
    
    phone_str = str(phone_val).strip()
    
    # Remove float representation (e.g. 1234567890.0)
    if phone_str.endswith('.0'):
        phone_str = phone_str[:-2]
        
    # Remove all non-digit characters
    digits = re.sub(r'\D', '', phone_str)
    
    # Remove leading zero if present
    if digits.startswith('0'):
        digits = digits[1:]
        
    # Standardize Indian phone numbers (10 digits -> prepend 91)
    if len(digits) == 10:
        return '91' + digits
    elif len(digits) == 12 and digits.startswith('91'):
        return digits
    elif len(digits) > 10 and digits.startswith('91'):
        # If it has 91 followed by 10 digits (sometimes extra digits are appended by mistake)
        return digits[:12]
        
    # Fallback return digits if format is different (could be foreign number)
    return digits if digits else None

def import_candidates():
    """Reads candidates from Excel and inserts them into SQLite (ignores duplicates)."""
    if not os.path.exists(EXCEL_FILE):
        print(f"[Error] Excel file not found: {EXCEL_FILE}")
        sys.exit(1)
        
    print(f"[Excel] Reading {EXCEL_FILE}...")
    df = pd.read_excel(EXCEL_FILE)
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    inserted_count = 0
    duplicate_count = 0
    invalid_count = 0
    
    for idx, row in df.iterrows():
        timestamp = str(row.get('Timestamp', ''))
        username = str(row.get('Username', ''))
        name = str(row.get('Name', '')).strip()
        mobile_raw = str(row.get('Mobile', ''))
        
        mobile_formatted = clean_phone(mobile_raw)
        
        if not mobile_formatted or len(mobile_formatted) < 10:
            # Insert with status 'invalid_number' directly
            try:
                cursor.execute("""
                    INSERT INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status, error_message)
                    VALUES (?, ?, ?, ?, ?, 'invalid_number', 'Could not parse number')
                """, (timestamp, username, name, mobile_raw, mobile_formatted))
                invalid_count += 1
            except sqlite3.IntegrityError:
                # Duplicate number
                duplicate_count += 1
            continue
            
        try:
            cursor.execute("""
                INSERT INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status)
                VALUES (?, ?, ?, ?, ?, 'pending')
            """, (timestamp, username, name, mobile_raw, mobile_formatted))
            inserted_count += 1
        except sqlite3.IntegrityError:
            duplicate_count += 1
            
    conn.commit()
    conn.close()
    
    print(f"[Import Summary] New: {inserted_count} | Duplicates skipped: {duplicate_count} | Invalid format: {invalid_count}")

def get_pending_candidates():
    """Retrieves all pending candidates from the SQLite database."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM candidates WHERE status = 'pending' ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return rows

def update_candidate_status(candidate_id, status, error_msg=None):
    """Updates candidate status and sent timestamp in the database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    sent_time = time.strftime("%Y-%m-%d %H:%M:%S") if status == 'sent' else None
    cursor.execute("""
        UPDATE candidates 
        SET status = ?, sent_time = ?, error_message = ? 
        WHERE id = ?
    """, (status, sent_time, error_msg, candidate_id))
    conn.commit()
    conn.close()

def build_message(name):
    """Builds the message, optionally personalizing with the candidate's first name."""
    if PERSONALIZE and name:
        # Extract first name
        first_name = name.split()[0].title()
        return f"Hi {first_name},\n\n{MESSAGE_TEMPLATE}"
    return MESSAGE_TEMPLATE

def send_messages():
    """Main execution loop for sending WhatsApp messages via Playwright."""
    pending = get_pending_candidates()
    total_pending = len(pending)
    
    if total_pending == 0:
        print("[Status] No pending messages to send!")
        speak("No pending messages left to send.")
        return
        
    print(f"[Status] Found {total_pending} pending candidates to send messages to.")
    speak(f"Starting WhatsApp automation. Found {total_pending} candidates to send messages to.")
    
    with sync_playwright() as p:
        print(f"[Browser] Launching Chromium with persistent session in {USER_DATA_DIR}...")
        # Launch persistent browser context to retain login session
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled" # Help bypass automation checks
            ],
            no_viewport=True
        )
        
        page = context.pages[0] if context.pages else context.new_page()
        
        # 1. Login/Initialization check
        print("[WhatsApp] Opening WhatsApp Web...")
        page.goto("https://web.whatsapp.com/")
        
        print("[WhatsApp] Checking login status. Please scan the QR code if not logged in.")
        print("=================================================================================")
        print(" ACTION REQUIRED: Please scan the QR code in the browser window with your phone.")
        print(" Once you are logged in and see your chat list on screen, ")
        print(" press ENTER in this terminal to start sending...")
        print("=================================================================================")
        speak("WhatsApp opened. Please scan the QR code in the browser window with your phone, and press Enter in the terminal.")
        input("Press Enter to continue...")
        print("[WhatsApp] Resuming...")
        speak("WhatsApp logged in successfully. Beginning message delivery.")
        time.sleep(3)  # Let it stabilize
        
        # 2. Main processing loop
        sent_count = 0
        failed_count = 0
        
        for idx, candidate in enumerate(pending, 1):
            if idx > TOTAL_LIMIT:
                print(f"\n[Limit Reached] Reached total limit of {TOTAL_LIMIT} messages for this run. Exiting to protect account.")
                speak(f"Reached total limit of {TOTAL_LIMIT} messages for this run. Exiting script.")
                break
                
            # Check if we should take a long break (after every BATCH_SIZE messages, but not before the first one)
            if idx > 1 and (idx - 1) % BATCH_SIZE == 0:
                break_duration = int(time.time() % (LONG_BREAK_MAX - LONG_BREAK_MIN + 1)) + LONG_BREAK_MIN
                print(f"\n[Long Break] Sent {idx - 1} messages in this session. Keeping browser open...")
                print(f"[Long Break] Pausing for {break_duration // 60} minutes and {break_duration % 60} seconds before starting the next batch...")
                speak(f"Batch complete. Sent {idx - 1} messages in total. Taking a {break_duration // 60} minute break.")
                for remaining in range(break_duration, 0, -10):
                    if remaining % 60 == 0 or remaining <= 30:
                        print(f"  [Break Timer] {remaining} seconds remaining...")
                    time.sleep(min(10, remaining))
                print("[Long Break] Break complete. Resuming next batch...\n")
                speak("Break complete. Resuming next batch.")
                
            candidate_id = candidate['id']
            name = candidate['name']
            phone = candidate['mobile_formatted']
            
            # Format message
            msg = build_message(name)
            encoded_msg = urllib.parse.quote(msg)
            
            # Construct send URL
            send_url = f"https://web.whatsapp.com/send?phone={phone}&text={encoded_msg}"
            
            print(f"\n[{idx}/{total_pending}] Sending message to {name} ({phone})...")
            
            try:
                page.goto(send_url)
                
                # Wait for chat screen or invalid number dialog
                success = False
                invalid = False
                wait_start = time.time()
                timeout = 35  # Max seconds to wait for page load / send button
                
                while time.time() - wait_start < timeout:
                    # Check for invalid phone number dialog
                    # Popups usually have text like "Phone number shared via url is invalid."
                    invalid_dialog = page.locator('text="Phone number shared via url is invalid."')
                    invalid_dialog_alt = page.locator('text="invalid"')
                    ok_btn = page.locator('button:has-text("OK")')
                    ok_btn_alt = page.locator('div[role="button"]:has-text("OK")')
                    
                    if invalid_dialog.is_visible() or invalid_dialog_alt.is_visible() or ok_btn.is_visible() or ok_btn_alt.is_visible():
                        print(f"  [X] Number {phone} is invalid or has no WhatsApp.")
                        invalid = True
                        
                        # Close the popup if visible
                        if ok_btn.is_visible():
                            ok_btn.click()
                        elif ok_btn_alt.is_visible():
                            ok_btn_alt.click()
                        time.sleep(1)
                        break
                    
                    # Check for send button
                    send_btn = page.locator('[data-testid="send"]')
                    if not send_btn.is_visible():
                        send_btn = page.locator('span[data-icon="send"]')
                        
                    if send_btn.is_visible():
                        send_btn.click()
                        print("  [✓] Send button clicked!")
                        success = True
                        break
                        
                    # Check for message text input container as fallback
                    input_box = page.locator('div[contenteditable="true"][data-tab="10"]')
                    if not input_box.is_visible():
                        input_box = page.locator('div[title="Type a message"]')
                        
                    if input_box.is_visible():
                        input_box.focus()
                        page.keyboard.press("Enter")
                        print("  [✓] Sent via pressing Enter!")
                        success = True
                        break
                        
                    time.sleep(0.5)
                
                if success:
                    # Wait 3 seconds to let message send out of queue before navigating away
                    time.sleep(3)
                    update_candidate_status(candidate_id, 'sent')
                    sent_count += 1
                elif invalid:
                    update_candidate_status(candidate_id, 'invalid_number', 'Phone number shared via url is invalid')
                    failed_count += 1
                else:
                    print("  [X] Timed out waiting for chat load or send action.")
                    update_candidate_status(candidate_id, 'failed', 'Timeout waiting for chat load')
                    failed_count += 1
                    
            except Exception as e:
                err_msg = str(e)
                print(f"  [Error] Failed to process {name}: {err_msg}")
                update_candidate_status(candidate_id, 'failed', err_msg)
                failed_count += 1
                
            # Inter-message delay to mimic human behavior
            if idx < total_pending:
                sleep_time = int(time.time() % (RANDOM_DELAY_MAX - RANDOM_DELAY_MIN + 1)) + RANDOM_DELAY_MIN
                print(f"  [Sleep] Waiting {sleep_time} seconds before next candidate...")
                time.sleep(sleep_time)
                
        print(f"\n[Run Complete] Sent: {sent_count} | Failed/Invalid: {failed_count}")
        speak(f"Run complete. Sent a total of {sent_count} messages successfully.")
        context.close()

if __name__ == "__main__":
    print("=== PlacementHub IIC WhatsApp Automation Script ===")
    init_db()
    
    print("\nStarting message delivery...")
    try:
        send_messages()
    except KeyboardInterrupt:
        print("\n[Terminated] Script interrupted by user. Progress has been saved in SQLite.")
    print("===============================================")
