import os
import sys
import time
import json
import sqlite3
from playwright.sync_api import sync_playwright

DB_FILE = "whatsapp_tracker.db"
SMS_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sms_config.json")

def load_config():
    with open(SMS_CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

CONFIG = load_config()

# Use default sender profile
SENDER_PROFILE = CONFIG["senders"][0]["profile_folder"]
USER_DATA_DIR = os.path.join(os.getcwd(), SENDER_PROFILE)

MESSAGE_TEMPLATE = """Dear Candidate,

Thank you for registering your interest in the PlacementHub Internship Program.

We are organizing a live Google Meet session where we'll demonstrate the PlacementHub platform, explain the Incentive-Based Internship Program, discuss how the incentives work, and answer your questions.

📅 Google Meet Details:
Demo - PlacementHub
Wednesday, 22 July · 12:00 – 1:00pm
Google Meet joining info : https://meet.google.com/dns-zxuj-unf

For your convenience, you can also review the program details here:
https://docs.google.com/document/d/184bERAqXKdZExA53FPrvPPQzeJqgcReYDIFmbDDoO1E/edit?usp=sharing

Note: If you have already accepted another internship opportunity or are no longer interested, please ignore this message.
You may send an email to csgorama@gmail.com to remove you from list for future messages

We look forward to meeting you!

PlacementHub Team"""

def ensure_test_record():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    timestamp = time.strftime('%Y/%m/%d %I:%M:%S %p GMT+5:30')
    username = 'CSGORAMA@gmail.com'
    name = 'Sandeep Jain'
    mobile_raw = '9860090620'
    mobile_formatted = '919860090620'
    
    try:
        c.execute('''
            INSERT INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
        ''', (timestamp, username, name, mobile_raw, mobile_formatted))
        print(f"[DB] Inserted test record: {name} ({mobile_formatted})")
    except sqlite3.IntegrityError:
        print(f"[DB] Test record {mobile_formatted} already exists.")
        
    conn.commit()
    
    c.execute("SELECT name, mobile_formatted FROM candidates WHERE mobile_formatted = ?", (mobile_formatted,))
    row = c.fetchone()
    conn.close()
    
    return row

def send_dry_run():
    # 1. DB setup & fetch
    row = ensure_test_record()
    if not row:
        print("[Error] Could not fetch test record.")
        return
        
    db_name, db_mobile = row
    
    # 2. Personalize Message
    first_name = db_name.split()[0].title()
    msg = MESSAGE_TEMPLATE.replace("Dear Candidate,", f"Dear {first_name},")
    
    local_phone = db_mobile[2:] if db_mobile.startswith('91') else db_mobile
    
    print(f"Starting dry run. Target number: {local_phone} ({db_name})")
    print("================== MESSAGE PREVIEW ==================")
    print(msg)
    print("=====================================================")

    # 3. Automation
    with sync_playwright() as p:
        print(f"[Browser] Launching Chromium with profile: {SENDER_PROFILE}...")
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            no_viewport=True
        )
        
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://messages.google.com/web")
        
        print("[Google Messages] Waiting for conversation list to ensure login...")
        try:
            page.locator("mws-conversation-list-item").first.wait_for(timeout=30000)
            print("[✓] Login successful.")
        except Exception:
            print("[!] Please ensure you are logged in. Could not detect conversation list automatically.")
            input("Press Enter once you are paired and the conversation list is visible...")
            
        time.sleep(3)
        
        print(f"Sending message to {local_phone}...")
        
        try:
            start_chat_btn = page.get_by_role("button", name="Start chat")
            if not start_chat_btn.is_visible(): start_chat_btn = page.locator("text=Start chat")
            if not start_chat_btn.is_visible(): start_chat_btn = page.locator("a[href*='conversations/new']")
            start_chat_btn.click()
            time.sleep(2)
            
            input_box = page.locator("input[placeholder*='Type a name']")
            if not input_box.is_visible(): input_box = page.locator("input[placeholder*='phone number']")
            if not input_box.is_visible(): input_box = page.locator("input[aria-label*='Contact search']")
            if not input_box.is_visible(): input_box = page.locator("input[type='text']")
            
            # Clear input box first
            input_box.fill("")
            time.sleep(0.5)
            input_box.fill(local_phone)
            time.sleep(2)
            
            # Press enter to select the first suggestion (works for both new numbers and existing contacts)
            page.keyboard.press("Enter")
            time.sleep(1)
            # Press enter again just in case it needs confirmation
            page.keyboard.press("Enter")
            time.sleep(3)
            
            text_box = page.locator("mws-message-compose div[contenteditable='true']")
            if not text_box.is_visible(): text_box = page.locator("mws-message-compose textarea")
            if not text_box.is_visible(): text_box = page.locator("[placeholder*='message' i]")
            if not text_box.is_visible(): text_box = page.locator("[aria-label*='message' i]")
            text_box.fill(msg)
            time.sleep(1.5)
            
            send_clicked = False
            send_selectors = [
                "button[aria-label*='send' i]", "button[aria-label*='sms' i]", "button[aria-label*='mms' i]",
                "button[aria-label*='rcs' i]", "button[data-e2e*='send' i]",
                "mws-message-compose button:has(mat-icon:has-text('send'))",
                "mws-message-compose button:has(mat-icon:has-text('Send'))"
            ]
            for selector in send_selectors:
                try:
                    btn = page.locator(selector)
                    if btn.is_visible():
                        btn.click()
                        send_clicked = True
                        break
                except:
                    continue
            
            if not send_clicked:
                text_box.focus()
                page.keyboard.press("Enter")
                
            print("  [✓] Message sent successfully (Dry Run).")
            time.sleep(3)
            
        except Exception as e:
            print(f"  [Error] Failed to send message: {str(e)}")
            
        print("Closing browser in 5 seconds...")
        time.sleep(5)
        context.close()

if __name__ == "__main__":
    send_dry_run()
