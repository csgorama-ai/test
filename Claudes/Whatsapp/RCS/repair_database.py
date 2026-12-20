import os
import re
import sys
import time
import sqlite3
from playwright.sync_api import sync_playwright


def resolve_db_path(db_name):
    # Check parent directory (/Users/sandeepjain/Downloads/Claudes/Whatsapp) first, then local directory
    parent_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), db_name)
    if os.path.exists(parent_path):
        return parent_path
    local_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), db_name)
    if os.path.exists(local_path):
        return local_path
    return parent_path

DB_FILE = resolve_db_path("whatsapp_tracker.db")
USER_DATA_DIR = os.path.join(os.getcwd(), "user_data_sms")

def clean_phone(phone_val):
    """Sanitizes and formats phone numbers to match database keys."""
    if not phone_val:
        return None
    phone_str = str(phone_val).strip()
    digits = re.sub(r'\D', '', phone_str)
    if digits.startswith('0'):
        digits = digits[1:]
    if len(digits) == 10:
        return '91' + digits
    elif len(digits) == 12 and digits.startswith('91'):
        return digits
    return digits if len(digits) >= 10 else None

def is_older_than_today(time_str):
    """Helper to detect if a timestamp string is older than today."""
    if not time_str:
        return False
    time_str = time_str.lower().strip()
    if "min" in time_str or "hr" in time_str or "now" in time_str:
        return False
    if "am" in time_str or "pm" in time_str:
        return False
    if "yesterday" in time_str or any(day in time_str for day in ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]):
        return True
    if "/" in time_str or any(m in time_str for m in ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]):
        return True
    return False

def get_timestamp(text):
    """Extracts the timestamp line from the conversation card inner text."""
    if not text:
        return ""
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    if len(lines) >= 2:
        for line in reversed(lines):
            if any(marker in line.lower() for marker in ["am", "pm", "min", "hr", "yesterday", "/"]) or any(day in line.lower() for day in ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]):
                return line
    return ""

def repair_database():
    if not os.path.exists(DB_FILE):
        print(f"[Error] Database file {DB_FILE} not found.")
        sys.exit(1)
        
    print("[Repair] Connecting to SQLite database...")
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Restore any candidates that were reset by the previous repair run back to 'sent_sms'
    # so we can re-verify them properly with keyboard navigation!
    cursor.execute("""
        UPDATE candidates 
        SET status = 'sent_sms', sent_time = NULL, error_message = NULL
        WHERE status = 'pending' AND error_message = 'Blank message reset by repair script'
    """)
    conn.commit()
    
    # Get all candidates currently marked as 'sent_sms'
    cursor.execute("SELECT id, name, mobile_formatted, status FROM candidates WHERE status = 'sent_sms'")
    sent_candidates = cursor.fetchall()
    
    if not sent_candidates:
        print("[Repair] No candidates currently marked as 'sent_sms' to verify. Database is clean.")
        conn.close()
        return
        
    print(f"[Repair] Found {len(sent_candidates)} candidates marked as 'sent_sms' to verify.")
    conn.close()
    
    # We will collect active chats from Google Messages Web
    seen_chats = {}  # formatted_number -> last_message_snippet
    
    with sync_playwright() as p:
        print(f"[Browser] Launching Chromium with persistent session in {USER_DATA_DIR}...")
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled"
            ],
            no_viewport=True
        )
        page = context.pages[0] if context.pages else context.new_page()
        
        print("[Google Messages] Loading web interface...")
        page.goto("https://messages.google.com/web")
        
        print("===============================================================================")
        print(" ACTION REQUIRED: Please log in/pair if needed. ")
        print(" Once your inbox conversation list is fully visible on screen, ")
        print(" press ENTER in this terminal to start scanning...")
        print("===============================================================================")
        input("Press Enter to start scanning...")
        
        # Wait for the conversation list to load and focus it
        try:
            first_item = page.locator("mws-conversation-list-item").first
            first_item.wait_for(timeout=15000)
            first_item.click()
            time.sleep(2)
            print("[Repair] Focused conversation list successfully.")
        except Exception as e:
            print(f"[Warning] Could not click-focus conversation list: {e}. Proceeding with scan anyway...")
            
        print("[Repair] Navigating and scanning list using ArrowDown keys...")
        # We traverse the list item-by-item (press ArrowDown 270 times to cover the list)
        for step in range(1, 270):
                items = page.locator("mws-conversation-list-item")
                count = items.count()
                
                # Auto-stop check: if the first few items at the top of the container are older than today, stop
                if count > 2:
                    try:
                        time_1 = get_timestamp(items.nth(1).inner_text())
                        time_2 = get_timestamp(items.nth(2).inner_text())
                        if is_older_than_today(time_1) and is_older_than_today(time_2):
                            print(f"\n[Repair] Reached chats older than today (Time 1: '{time_1}', Time 2: '{time_2}'). Stopping scan.")
                            break
                    except Exception:
                        pass
                
                for i in range(count):
                    try:
                        text = items.nth(i).inner_text()
                        lines = [line.strip() for line in text.split('\n') if line.strip()]
                        if len(lines) >= 2:
                            title = lines[0]
                            # Look for the last message snippet line
                            snippet = ""
                            for line in lines[1:]:
                                # Skip timestamp lines
                                if not any(marker in line for marker in ["AM", "PM", "min", "hr", "yesterday", "yesterday", "/"]):
                                    snippet = line
                                    break
                            
                            clean_num = clean_phone(title)
                            if clean_num:
                                seen_chats[clean_num] = snippet
                    except Exception:
                        continue
                
                # Move focus down (Google Messages Web automatically scrolls list to keep selection in view)
                page.keyboard.press("ArrowDown")
                time.sleep(0.15) # Wait for selection focus to shift and load
                
                if step % 30 == 0:
                    print(f"  [Scan Progress] Traversed {step} steps. Scanned {len(seen_chats)} unique chats so far...")
                    
        context.close()
        
    # Process SQLite updates
    print("\n[Repair] Syncing with database...")
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    verified_count = 0
    reset_count = 0
    
    for cid, name, phone, status in sent_candidates:
        # Check if we saw this phone number during the scan
        last_msg = seen_chats.get(phone, "").lower()
        
        # Verify if it was actually sent:
        # It must be found in the list and the last message must start with "you:" or contain text showing it was sent
        is_actually_sent = False
        if phone in seen_chats:
            if last_msg.startswith("you:") or "received your application" in last_msg or "Forms" in last_msg:
                is_actually_sent = True
        
        if is_actually_sent:
            verified_count += 1
        else:
            # Not found or blank/unsent (e.g. "Texting with...", "Draft:", or empty)
            print(f"  [Reset] {name} ({phone}) -> Reset to 'pending' (No message sent. Last snippet: '{seen_chats.get(phone, 'Not Found')}')")
            cursor.execute("UPDATE candidates SET status = 'pending', sent_time = NULL, error_message = 'Blank message reset by repair script' WHERE id = ?", (cid,))
            reset_count += 1
            
    conn.commit()
    conn.close()
    
    print(f"\n[Repair Complete] Verified Sent: {verified_count} | Reset to Pending: {reset_count}")

if __name__ == "__main__":
    print("=== PlacementHub Google Messages Database Repair ===")
    repair_database()
    print("====================================================")
