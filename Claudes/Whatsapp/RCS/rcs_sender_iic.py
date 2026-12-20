import os
import re
import sys
import time
import json
import sqlite3
import subprocess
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

def resolve_db_path(db_name):
    # Check parent directory (/Users/sandeepjain/Downloads/Claudes/Whatsapp) first, then local directory
    parent_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), db_name)
    if os.path.exists(parent_path):
        return parent_path
    local_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), db_name)
    if os.path.exists(local_path):
        return local_path
    return parent_path

DB_FILE = resolve_db_path("iic_whatsapp_tracker.db")
CAMPAIGN_NAME = None   # Set dynamically at startup via campaign selection
PERSONALIZE = True  # Add "Dear [Name]," at the beginning of the message instead of "Dear Candidate,"

SMS_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sms_config.json")

def load_config():
    """Loads timing and sender settings from sms_config.json."""
    if not os.path.exists(SMS_CONFIG_FILE):
        print(f"[Warning] Config file not found: {SMS_CONFIG_FILE}. Using defaults.")
        return {
            "delay": {"min_seconds": 20, "max_seconds": 40},
            "batch": {"size": 15, "long_break_min_seconds": 180, "long_break_max_seconds": 300},
            "senders": [
                {"number": "8275472153", "daily_limit": 250, "profile_folder": "user_data_sms_8275472153", "label": "8275472153 [Default]"},
                {"number": "7249072620", "daily_limit": 250, "profile_folder": "user_data_sms", "label": "7249072620"}
            ]
        }
    with open(SMS_CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    print(f"[Config] Loaded settings from {SMS_CONFIG_FILE}")
    return cfg

CONFIG = load_config()

# Timing constants — loaded from sms_config.json
RANDOM_DELAY_MIN = CONFIG["delay"]["min_seconds"]
RANDOM_DELAY_MAX = CONFIG["delay"]["max_seconds"]
BATCH_SIZE       = CONFIG["batch"]["size"]
LONG_BREAK_MIN   = CONFIG["batch"]["long_break_min_seconds"]
LONG_BREAK_MAX   = CONFIG["batch"]["long_break_max_seconds"]

# Global variables set at startup via sender selection
SENDER_NUMBER = CONFIG["senders"][0]["number"]
USER_DATA_DIR = os.path.join(os.getcwd(), CONFIG["senders"][0]["profile_folder"])
TOTAL_LIMIT   = CONFIG["senders"][0]["daily_limit"]
MESSAGE_TEMPLATE = """Subject: Invitation to Join PlacementHub's Founding Academic Advisory Board

Dear Professor,

I hope this message finds you well.

My name is Sandeep Jain, Founder of PlacementHub—a platform being built to simplify and modernize campus placements by connecting students, colleges, and employers through a single integrated system.

I came across your profile while exploring your college website and felt that your experience would make your feedback extremely valuable.

A brief introduction about myself:
- B.Tech, IIT Kanpur
- PGDM, IIM Lucknow
- PMP Certified
- Over 30 years of experience in technology, product management, and large-scale program delivery
- Former Global Delivery Manager at IBM, leading global delivery teams and enterprise projects across India, the USA, Brazil, and other geographies
- Currently leading the development of PlacementHub with the vision of making campus placements more efficient, transparent, and industry-connected.

Rather than building the platform in isolation, we are inviting a select group of faculty members and placement professionals from across India to help shape PlacementHub before its wider rollout.

As an early collaborator, you will have the opportunity to:
- Share practical insights that directly influence our product roadmap.
- Receive priority access to pilot the platform in your institution.
- Explore AI-powered tools for student readiness, skill-gap analysis, and placement analytics.
- Be recognized as a Founding Academic Advisor for your valuable contributions during the platform's evolution.

My objective is not to sell software, but to build a solution that genuinely addresses the day-to-day challenges faced by faculty, placement teams, students, and recruiters.

I would be grateful if you could spare 20–30 minutes for a brief online discussion or product demonstration. Even if PlacementHub is not immediately relevant to your institution, your experience and suggestions would be invaluable in helping us create a platform that benefits colleges across India.

You can learn more about me here:
LinkedIn: https://www.linkedin.com/in/jain35/

If you're interested, simply reply with "Yes" or let me know a convenient day and time. I would be delighted to schedule a meeting at your convenience.

Thank you for your time and consideration. I look forward to the opportunity to learn from your experience.

Warm regards,

Sandeep Jain
Founder – PlacementHub
📧 sandeepjain200019@gmail.com
📱 WhatsApp/Mobile: +91 7249072620
LinkedIn: https://www.linkedin.com/in/jain35/"""

# Global variables set at startup
SENDER_NUMBER = "8275472153"
USER_DATA_DIR = os.path.join(os.getcwd(), "user_data_sms_8275472153")
TOTAL_LIMIT = 250

def init_db():
    """Initializes the database and creates all required tables if they don't exist."""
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
    
    # Campaigns table — each campaign is a named outreach run
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT UNIQUE NOT NULL,
            description TEXT,
            created_at  TEXT,
            status      TEXT DEFAULT 'active'
        )
    """)
    
    # campaign_deliveries — one row per candidate × campaign × channel
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaign_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER,
            campaign_name TEXT,
            channel TEXT DEFAULT 'sms',
            sender_number TEXT,
            status TEXT,
            sent_time TEXT,
            error_message TEXT,
            FOREIGN KEY(candidate_id) REFERENCES candidates(id)
        )
    """)
    
    # Ignore list table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ignore_list (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            phone TEXT,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Migrations
    try:
        cursor.execute("SELECT contact_value FROM ignore_list LIMIT 1")
        cursor.execute("DROP TABLE ignore_list")
        cursor.execute("""
            CREATE TABLE ignore_list (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                email TEXT,
                phone TEXT,
                added_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
    except Exception:
        pass
        
    try:
        cursor.execute("ALTER TABLE ignore_list ADD COLUMN name TEXT")
    except Exception:
        pass
    
    # Migration: add channel column to older DBs
    try:
        cursor.execute("ALTER TABLE campaign_deliveries ADD COLUMN channel TEXT DEFAULT 'sms'")
        cursor.execute("UPDATE campaign_deliveries SET channel='email' WHERE sender_number LIKE '%@%'")
        cursor.execute("UPDATE campaign_deliveries SET channel='sms' WHERE channel IS NULL OR channel NOT IN ('sms', 'email')")
    except Exception:
        pass
        
    # Auto-insert the new campaign so the user doesn't have to type it manually
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO campaigns (name, description, created_at, status)
            VALUES (?, ?, date('now'), 'active')
        """, ("iic_rcs_outreach_2026", "IIC RCS Outreach Campaign - Jul 2026"))
    except Exception:
        pass
    
    conn.commit()
    conn.close()

def list_campaigns_with_stats():
    """Returns all campaigns with per-channel delivery counts and remaining targets."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM campaigns ORDER BY created_at DESC")
    campaigns = cursor.fetchall()
    
    total_candidates = cursor.execute("SELECT COUNT(*) FROM candidates WHERE status != 'invalid_number'").fetchone()[0]
    
    result = []
    for c in campaigns:
        name = c['name']
        sms_sent = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND channel = 'sms' AND status IN ('sent_sms', 'sent')
        """, (name,)).fetchone()[0]
        email_sent = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND channel = 'email' AND status = 'sent_email'
        """, (name,)).fetchone()[0]
        remaining = total_candidates - sms_sent
        result.append({
            'id': c['id'], 'name': name, 'description': c['description'],
            'status': c['status'], 'created_at': c['created_at'],
            'sms_sent': sms_sent, 'email_sent': email_sent,
            'total': total_candidates, 'remaining_sms': remaining
        })
    conn.close()
    return result

def select_or_create_campaign():
    """Interactive campaign selector. Returns the chosen campaign name."""
    campaigns = list_campaigns_with_stats()
    
    print("\n" + "=" * 65)
    print(" CAMPAIGN SELECTION")
    print("=" * 65)
    
    if campaigns:
        for i, c in enumerate(campaigns, 1):
            status_tag = f"[{c['status'].upper()}]"
            print(f"  {i}. {c['name']} {status_tag}")
            print(f"       {c['description'] or ''}")
            print(f"       SMS: {c['sms_sent']} sent | Email: {c['email_sent']} sent | Remaining SMS: {c['remaining_sms']}")
    else:
        print("  (No campaigns found)")
    
    new_opt = len(campaigns) + 1
    print(f"  {new_opt}. [Create new campaign]")
    print("=" * 65)
    
    try:
        choice = input(f"Select campaign (1-{new_opt}): ").strip()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
    
    try:
        idx = int(choice)
    except ValueError:
        idx = 1  # default to first
    
    if 1 <= idx <= len(campaigns):
        selected = campaigns[idx - 1]
        print(f"\n[✓] Selected campaign: {selected['name']}")
        print(f"    Remaining to SMS: {selected['remaining_sms']}")
        return selected['name']
    else:
        # Create new campaign
        try:
            name = input("Enter new campaign name (e.g. incentive_based_internships): ").strip()
            if not name:
                print("[Error] Name cannot be empty. Exiting.")
                sys.exit(1)
            desc = input("Enter description (optional): ").strip()
        except KeyboardInterrupt:
            print("\nExiting.")
            sys.exit(0)
        
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO campaigns (name, description, created_at, status)
            VALUES (?, ?, ?, 'active')
        """, (name, desc, time.strftime("%Y-%m-%d")))
        conn.commit()
        conn.close()
        print(f"\n[✓] Created new campaign: {name}")
        return name

def get_sent_today_count(sender_number):
    """Counts how many SMS messages have been successfully sent by this sender today (local time)."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE sender_number = ?
          AND channel = 'sms'
          AND status IN ('sent_sms', 'sent')
          AND date(sent_time) = date('now', 'localtime')
    """, (sender_number,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_target_candidates(campaign_name):
    """Retrieves candidates not yet successfully SMS'd for this campaign (channel='sms')."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM candidates 
        WHERE status != 'invalid_number'
          AND TRIM(mobile_formatted) NOT IN (SELECT TRIM(phone) FROM ignore_list WHERE phone IS NOT NULL)
          AND id NOT IN (
              SELECT candidate_id FROM campaign_deliveries 
              WHERE campaign_name = ?
                AND channel = 'sms'
                AND status IN ('sent_sms', 'sent')
          )
        ORDER BY id ASC
    """, (campaign_name,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def update_campaign_delivery(candidate_id, campaign_name, sender_number, status, error_msg=None):
    """Logs/updates SMS delivery for this campaign+channel='sms'. Never touches email rows."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    sent_time = time.strftime("%Y-%m-%d %H:%M:%S") if status == 'sent_sms' else None
    
    # Look for an existing SMS delivery row for this candidate+campaign
    cursor.execute("""
        SELECT id FROM campaign_deliveries 
        WHERE candidate_id = ? AND campaign_name = ? AND channel = 'sms'
    """, (candidate_id, campaign_name))
    row = cursor.fetchone()
    
    if row:
        cursor.execute("""
            UPDATE campaign_deliveries 
            SET sender_number = ?, status = ?, sent_time = ?, error_message = ? 
            WHERE id = ?
        """, (sender_number, status, sent_time, error_msg, row[0]))
    else:
        cursor.execute("""
            INSERT INTO campaign_deliveries (candidate_id, campaign_name, channel, sender_number, status, sent_time, error_message)
            VALUES (?, ?, 'sms', ?, ?, ?, ?)
        """, (candidate_id, campaign_name, sender_number, status, sent_time, error_msg))
    
    # Update candidates table status — never downgrade from sent_sms
    if status == 'sent_sms':
        cursor.execute("""
            UPDATE candidates 
            SET status = 'sent_sms', sent_time = ?, error_message = NULL 
            WHERE id = ?
        """, (sent_time, candidate_id))
    elif status == 'failed_sms':
        cursor.execute("""
            UPDATE candidates 
            SET status = 'failed_sms', error_message = ? 
            WHERE id = ? AND status NOT IN ('sent', 'sent_sms')
        """, (error_msg, candidate_id))
        
    conn.commit()
    conn.close()

def build_message(name):
    """Builds the message, optionally personalizing with the candidate's name."""
    if PERSONALIZE and name:
        return MESSAGE_TEMPLATE.replace("[Name]", f"{name}")
    return MESSAGE_TEMPLATE

def send_sms():
    """Main execution loop for sending SMS via Google Messages for Web."""
    targets = get_target_candidates(CAMPAIGN_NAME)
    total_targets = len(targets)
    
    if total_targets == 0:
        print("[Status] No pending candidates left to message for this campaign!")
        speak("No pending candidates left to message.")
        return

    # Fetch counts for real-time progress logging
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM candidates WHERE status != 'invalid_number'")
    total_db_records = cursor.fetchone()[0]
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE campaign_name = ? AND channel = 'sms' AND status IN ('sent_sms', 'sent')
    """, (CAMPAIGN_NAME,))
    already_sent_sms = cursor.fetchone()[0]
    conn.close()
        
    print(f"[Status] Found {total_targets} candidates to send SMS to.")
    speak(f"Starting SMS automation. Found {total_targets} candidates to send messages to.")
    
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
        
        # 1. Login/Initialization check
        print("[Google Messages] Opening Messages for Web...")
        page.goto("https://messages.google.com/web")
        
        # Check login automatically
        print("[Google Messages] Checking login/pairing status...")
        logged_in = False
        try:
            # Check if conversation list item is visible
            page.locator("mws-conversation-list-item").first.wait_for(timeout=10000)
            logged_in = True
            print("[✓] Login/pairing detected automatically.")
        except Exception:
            print("[!] Conversation list not detected automatically yet.")

        if logged_in:
            confirm = input("Login detected! Press Enter to proceed, or type 'c' to close script: ").strip().lower()
            if confirm == 'c':
                print("[Exit] Closing script.")
                context.close()
                sys.exit(0)
        else:
            speak("Google Messages opened. Please scan the QR code to pair your device.")
            while True:
                print("\n=========================================================================")
                print(" ACTION REQUIRED: Please scan the QR code in the browser window with your phone.")
                print(" Once you are paired and see your conversation list on screen, ")
                print("=========================================================================")
                ans = input("Is the login successful? (y / n - retry detection / c - close script): ").strip().lower()
                if ans == 'y':
                    try:
                        page.locator("mws-conversation-list-item").first.wait_for(timeout=5000)
                        print("[✓] Confirmed conversation list is visible.")
                        break
                    except Exception:
                        print("[Warning] Conversation list still not visible on screen. Are you sure?")
                        confirm_anyway = input("Proceed anyway? (y/n): ").strip().lower()
                        if confirm_anyway == 'y':
                            break
                elif ans == 'c':
                    print("[Exit] Closing script.")
                    context.close()
                    sys.exit(0)
                else:
                    print("[Retry] Checking login status again...")
        
        print("[Google Messages] Resuming...")
        speak("Device paired successfully. Beginning message delivery.")
        time.sleep(3)  # Let it stabilize
        
        # 2. Main processing loop
        sent_count = 0
        failed_count = 0
        
        for idx, candidate in enumerate(targets, 1):
            if idx > TOTAL_LIMIT:
                print(f"\n[Limit Reached] Reached daily limit constraint ({TOTAL_LIMIT} messages left for today). Exiting.")
                speak(f"Reached daily limit constraint. Exiting script.")
                break
                
            # Check for long break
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
            
            # Format phone number for typing
            local_phone = phone
            if phone.startswith('91') and len(phone) == 12:
                local_phone = phone[2:]
                
            msg = build_message(name)
            
            current_sent = already_sent_sms + sent_count
            total_pending = total_targets - (idx - 1)
            cycle_pending = min(total_targets, TOTAL_LIMIT) - (idx - 1)
            cycle_sent = idx - 1
            
            print(f"\n[{time.strftime('%H:%M:%S')}] [DB Total: {total_db_records} | Sent: {current_sent} | Pending: {total_pending} | Cycle Limit: {TOTAL_LIMIT} | Cycle Sent: {cycle_sent} | Cycle Pending: {cycle_pending}] Sending SMS to {name} ({local_phone})...")
            
            try:
                # 1. Click "Start chat"
                start_chat_btn = page.get_by_role("button", name="Start chat")
                if not start_chat_btn.is_visible():
                    start_chat_btn = page.locator("text=Start chat")
                if not start_chat_btn.is_visible():
                    start_chat_btn = page.locator("a[href*='conversations/new']")
                    
                start_chat_btn.click()
                time.sleep(2)
                
                # 2. Wait for contact input field
                input_box = page.locator("input[placeholder*='Type a name']")
                if not input_box.is_visible():
                    input_box = page.locator("input[placeholder*='phone number']")
                if not input_box.is_visible():
                    input_box = page.locator("input[aria-label*='Contact search']")
                if not input_box.is_visible():
                    input_box = page.locator("input[type='text']")
                    
                # Type phone number
                input_box.fill(local_phone)
                time.sleep(2) # Wait for suggestion list to populate
                
                # In Google Messages Web, typing a new number shows a dropdown list item "Send to [number]"
                send_to_option = page.locator(f"text='Send to {local_phone}'")
                send_to_option_alt = page.locator("text='Send to'")
                
                if send_to_option.is_visible():
                    send_to_option.click()
                    print("  [✓] Selected 'Send to' suggestion option.")
                elif send_to_option_alt.is_visible():
                    send_to_option_alt.first.click()
                    print("  [✓] Selected generic 'Send to' suggestion option.")
                else:
                    # Fallback to pressing Enter key
                    page.keyboard.press("Enter")
                    print("  [✓] Pressed Enter as fallback.")
                    
                time.sleep(3) # Wait for conversation thread to load
                
                # 3. Locate text composition box
                text_box = page.locator("mws-message-compose div[contenteditable='true']")
                if not text_box.is_visible():
                    text_box = page.locator("mws-message-compose textarea")
                if not text_box.is_visible():
                    text_box = page.locator("[placeholder*='message' i]")
                if not text_box.is_visible():
                    text_box = page.locator("[aria-label*='message' i]")
                    
                if not text_box.is_visible():
                    raise Exception("Could not find message input text box")
                    
                # Type the message
                text_box.fill(msg)
                time.sleep(1.5)
                
                # 4. Click Send Button
                send_clicked = False
                send_selectors = [
                    "button[aria-label*='send' i]",
                    "button[aria-label*='sms' i]",
                    "button[aria-label*='mms' i]",
                    "button[aria-label*='rcs' i]",
                    "button[data-e2e*='send' i]",
                    "mws-message-compose button:has(mat-icon:has-text('send'))",
                    "mws-message-compose button:has(mat-icon:has-text('Send'))",
                    "mws-message-compose button"
                ]
                
                for selector in send_selectors:
                    try:
                        btn = page.locator(selector)
                        if btn.is_visible():
                            btn.click()
                            print("  [✓] SMS sent successfully via button click!")
                            send_clicked = True
                            break
                    except Exception:
                        continue
                        
                if not send_clicked:
                    try:
                        compose_area = page.locator("mws-message-compose")
                        if compose_area.is_visible():
                            buttons = compose_area.locator("button")
                            btn_count = buttons.count()
                            if btn_count > 0:
                                last_btn = buttons.nth(btn_count - 1)
                                last_btn.click()
                                print("  [✓] SMS sent via last button (5th icon) in compose area!")
                                send_clicked = True
                    except Exception as e:
                        print(f"  [Info] Failed relative button fallback: {e}")
                        
                if not send_clicked:
                    # Fallback to pressing Enter key
                    text_box.focus()
                    page.keyboard.press("Enter")
                    print("  [✓] SMS sent via Enter key fallback!")
                    
                update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'sent_sms')
                sent_count += 1
                    
                time.sleep(2) # Stabilize after send
                
            except Exception as e:
                err_msg = str(e)
                print(f"  [{time.strftime('%H:%M:%S')}] [Error] Failed to send to {name}: {err_msg}")
                update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'failed_sms', err_msg)
                failed_count += 1
                
            # Inter-message delay
            if idx < total_targets:
                sleep_time = int(time.time() % (RANDOM_DELAY_MAX - RANDOM_DELAY_MIN + 1)) + RANDOM_DELAY_MIN
                print(f"  [{time.strftime('%H:%M:%S')}] [Sleep] Waiting {sleep_time} seconds before next contact...")
                time.sleep(sleep_time)
                
        print(f"\n[Run Complete] SMS Sent: {sent_count} | Failed: {failed_count}")
        speak(f"Run complete. Sent a total of {sent_count} messages successfully.")
        context.close()

if __name__ == "__main__":
    print("=== PlacementHub IIC Google Messages RCS Automation ===")
    init_db()
    
    # Campaign selection
    CAMPAIGN_NAME = select_or_create_campaign()
    
    # Message preview
    print(f"\n[Message Preview]")
    print("--------------------------------------------------")
    for line in MESSAGE_TEMPLATE.split("\n"):
        print(f"  {line}")
    print("--------------------------------------------------")
    
    # Sender selection — options loaded from sms_config.json
    senders = CONFIG["senders"]
    print("\nSelect the mobile number to use for sending RCS messages:")
    for i, s in enumerate(senders, 1):
        default_tag = " [Default]" if i == 1 else ""
        print(f"  {i}. {s['label']}{default_tag}  (Daily Limit: {s['daily_limit']}, Profile: {s['profile_folder']})")
    
    try:
        choice = input(f"Enter choice (1-{len(senders)}, default 1): ").strip()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
    
    try:
        sender_idx = int(choice) - 1
        if sender_idx < 0 or sender_idx >= len(senders):
            sender_idx = 0
    except ValueError:
        sender_idx = 0
    
    selected_sender = senders[sender_idx]
    SENDER_NUMBER = selected_sender["number"]
    daily_limit   = selected_sender["daily_limit"]
    profile_folder = selected_sender["profile_folder"]
        
    USER_DATA_DIR = os.path.join(os.getcwd(), profile_folder)
    
    sent_today = get_sent_today_count(SENDER_NUMBER)
    print(f"\n[Status] Selected sender  : {SENDER_NUMBER}")
    print(f"[Status] Campaign         : {CAMPAIGN_NAME}")
    print(f"[Status] Daily limit      : {daily_limit} messages")
    print(f"[Status] Already sent today: {sent_today} messages")
    
    remaining_limit = daily_limit - sent_today
    if remaining_limit <= 0:
        print(f"\n[Limit Reached] Daily limit of {daily_limit} messages for {SENDER_NUMBER} has already been reached today.")
        speak(f"Daily limit for {SENDER_NUMBER} reached. Exiting.")
        sys.exit(0)
        
    TOTAL_LIMIT = remaining_limit
    print(f"[Status] Can send up to {TOTAL_LIMIT} messages in this run.")
    
    print("\nStarting SMS delivery...")
    try:
        send_sms()
    except KeyboardInterrupt:
        print("\n[Terminated] Script interrupted by user. Progress saved in SQLite.")
    print("==================================================")
