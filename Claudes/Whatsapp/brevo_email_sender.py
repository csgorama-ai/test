import os
import sys
import time
import sqlite3
import json
import random
import urllib.parse
import re
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
import brevo_tracker
import urllib3.response
if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
    urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
    urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException

DB_FILE = "whatsapp_tracker.db"
CAMPAIGN_NAME = None   # Set dynamically at startup via campaign selection
SUBJECT = "Live Google Meet Session - PlacementHub Internship"
DAILY_LIMIT = 290

# Path to the mail_config.json in the investment project
MAIL_CONFIG_PATH = r"/Users/sandeepjain/Downloads/Claudes/investment/config/mail_config.json"

# Delay and batching configuration
RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 5
BATCH_SIZE = 15
BREAK_MIN = 30
BREAK_MAX = 60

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

def load_brevo_config():
    """Loads Brevo API key and sender credentials from the investment project's config."""
    if not os.path.exists(MAIL_CONFIG_PATH):
        raise FileNotFoundError(f"Brevo mail config not found at: {MAIL_CONFIG_PATH}")
    
    with open(MAIL_CONFIG_PATH, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    brevo = config.get("brevo", {})
    api_key = brevo.get("api_key", "").strip()
    sender = brevo.get("sender", {})
    sender_email = sender.get("email", "").strip()
    sender_name = sender.get("name", "PlacementHub Team").strip()
    
    if not api_key:
        raise ValueError("API key not found in Brevo mail config.")
    if not sender_email:
        raise ValueError("Sender email not found in Brevo mail config.")
        
    return api_key, sender_email, sender_name

def init_db():
    """Initializes the database and ensures all required tables exist with channel column."""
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
        """, ("live_demo_jul_22", "Google Meet Live Demo Invite - Jul 22 2026"))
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
    
    total_candidates = cursor.execute(
        "SELECT COUNT(*) FROM candidates WHERE status != 'invalid_number' AND username LIKE '%@%'"
    ).fetchone()[0]
    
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
        remaining = total_candidates - email_sent
        result.append({
            'id': c['id'], 'name': name, 'description': c['description'],
            'status': c['status'], 'created_at': c['created_at'],
            'sms_sent': sms_sent, 'email_sent': email_sent,
            'total': total_candidates, 'remaining_email': remaining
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
            print(f"       SMS: {c['sms_sent']} sent | Email: {c['email_sent']} sent | Remaining Email: {c['remaining_email']}")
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
        idx = 1
    
    if 1 <= idx <= len(campaigns):
        selected = campaigns[idx - 1]
        print(f"\n[✓] Selected campaign: {selected['name']}")
        print(f"    Remaining to email: {selected['remaining_email']}")
        return selected['name']
    else:
        try:
            name = input("Enter new campaign name: ").strip()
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


def get_sent_today_count(sender_email):
    """Counts emails sent today (local time) via the email channel."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE channel = 'email'
          AND status = 'sent_email' 
          AND date(sent_time, '-5 hours', '-30 minutes') = date('now', 'localtime', '-5 hours', '-30 minutes')
    """)
    local_count = cursor.fetchone()[0]
    conn.close()
    
    tracker_status = brevo_tracker.get_status(sender_email)
    return max(local_count, tracker_status['sent_today'])

def get_target_candidates(campaign_name):
    """Retrieves candidates who have a valid email and haven't been emailed yet for this campaign (channel='email')."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM candidates 
        WHERE status != 'invalid_number'
          AND username LIKE '%@%'
          AND TRIM(username) NOT IN (SELECT TRIM(email) FROM ignore_list WHERE email IS NOT NULL)
          AND id NOT IN (
              SELECT candidate_id FROM campaign_deliveries 
              WHERE campaign_name = ?
                AND channel = 'email'
                AND status = 'sent_email'
          )
        ORDER BY id ASC
    """, (campaign_name,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def log_email_delivery(candidate_id, campaign_name, sender_email, status, error_msg=None):
    """Logs email delivery result. Only touches channel='email' rows — never overwrites SMS records."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    sent_time = time.strftime("%Y-%m-%d %H:%M:%S") if status == 'sent_email' else None
    
    # Check if a delivery entry exists for this specific channel (email)
    cursor.execute("""
        SELECT id FROM campaign_deliveries 
        WHERE candidate_id = ? AND campaign_name = ? AND channel = 'email'
    """, (candidate_id, campaign_name))
    row = cursor.fetchone()
    
    if row:
        cursor.execute("""
            UPDATE campaign_deliveries 
            SET sender_number = ?, status = ?, sent_time = ?, error_message = ? 
            WHERE id = ?
        """, (sender_email, status, sent_time, error_msg, row[0]))
    else:
        cursor.execute("""
            INSERT INTO campaign_deliveries (candidate_id, campaign_name, channel, sender_number, status, sent_time, error_message)
            VALUES (?, ?, 'email', ?, ?, ?, ?)
        """, (candidate_id, campaign_name, sender_email, status, sent_time, error_msg))
    
    # Update candidates table — never downgrade a candidate who already has sent_sms
    if status == 'sent_email':
        cursor.execute("""
            UPDATE candidates 
            SET status = 'sent_email', sent_time = COALESCE(sent_time, ?), error_message = NULL 
            WHERE id = ? AND status NOT IN ('sent', 'sent_sms')
        """, (sent_time, candidate_id))
        
    conn.commit()
    conn.close()

def build_email_body(name):
    """Generates email body, personalizing the salutation if a candidate name is available."""
    if name:
        first_name = name.split()[0].title()
        salutation = f"Dear {first_name},"
    else:
        salutation = "Dear Candidate,"
    
    body = f"""<p>{salutation}</p>
<p>Thank you for registering your interest in the PlacementHub Internship Program.</p>
<p>We are organizing a live Google Meet session where we'll demonstrate the PlacementHub platform, explain the Incentive-Based Internship Program, discuss how the incentives work, and answer your questions.</p>
<p>📅 <strong>Google Meet Details:</strong><br>
Demo - PlacementHub<br>
Wednesday, 22 July &middot; 12:00 &ndash; 1:00pm<br>
Google Meet joining info: <a href="https://meet.google.com/dns-zxuj-unf">https://meet.google.com/dns-zxuj-unf</a></p>
<p>For your convenience, you can also review the program details here:<br>
<a href="https://docs.google.com/document/d/184bERAqXKdZExA53FPrvPPQzeJqgcReYDIFmbDDoO1E/edit?usp=sharing">https://docs.google.com/document/d/184bERAqXKdZExA53FPrvPPQzeJqgcReYDIFmbDDoO1E/edit?usp=sharing</a></p>
<p><em>Note:</em> If you have already accepted another internship opportunity or are no longer interested, please ignore this message.<br>
You may send an email to <a href="mailto:csgorama@gmail.com">csgorama@gmail.com</a> to remove you from list for future messages.</p>
<p>We look forward to meeting you!</p>
<p>PlacementHub Team</p>"""
    return body

def send_emails(api_key, sender_email, sender_name):
    """Main loop for executing email outreach via Brevo API."""
    # Fetch counts for real-time progress logging
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM candidates WHERE status != 'invalid_number' AND username LIKE '%@%'")
    total_db_records = cursor.fetchone()[0]
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE campaign_name = ? AND channel = 'email' AND status = 'sent_email'
    """, (CAMPAIGN_NAME,))
    already_sent_email = cursor.fetchone()[0]
    conn.close()

    targets = get_target_candidates(CAMPAIGN_NAME)
    total_targets = len(targets)
    
    if total_targets == 0:
        print("[Status] No pending candidates left to email for this campaign!")
        return
        
    sent_today = get_sent_today_count(sender_email)
    remaining_limit = DAILY_LIMIT - sent_today
    
    print(f"[Status] Found {total_targets} candidates to email.")
    print(f"[Status] Daily limit: {DAILY_LIMIT} emails")
    print(f"[Status] Already sent today: {sent_today} emails")
    
    if remaining_limit <= 0:
        print("\n[Limit Reached] Daily limit of 275 emails has already been reached today.")
        return
        
    run_limit = min(remaining_limit, total_targets)
    print(f"[Status] Can send up to {run_limit} emails in this run.")
    
    # Prompt the user to proceed
    print("\n--------------------------------------------------")
    print(" Press ENTER to start sending emails...")
    print(" Or type 'c' and press Enter to cancel/close...")
    print("--------------------------------------------------")
    try:
        ans = input().strip().lower()
        if ans == 'c':
            print("Exiting.")
            sys.exit(0)
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
        
    # Configure Brevo API SDK
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = api_key
    api = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))
    
    sent_count = 0
    failed_count = 0
    
    for idx, candidate in enumerate(targets, 1):
        if brevo_tracker.get_status(sender_email)['consecutive_failures'] >= 3:
            print(f"\n[Failure Limit Reached] Account {sender_email} had 3 consecutive failures. Exiting.")
            break
            
        if idx > run_limit:
            print(f"\n[Limit Reached] Reached daily limit constraint ({run_limit} emails). Exiting.")
            break
            
        # Check for break
        if idx > 1 and (idx - 1) % BATCH_SIZE == 0:
            break_duration = random.randint(BREAK_MIN, BREAK_MAX)
            print(f"\n[{time.strftime('%H:%M:%S')}] [Break] Sent {idx - 1} emails in this session. Pausing for {break_duration} seconds...")
            time.sleep(break_duration)
            print(f"[{time.strftime('%H:%M:%S')}] [Break] Resuming...\n")
            
        candidate_id = candidate['id']
        name = candidate['name']
        raw_email = candidate['username'] or ''
        unquoted = urllib.parse.unquote(raw_email).strip().lower()
        if any(ext in unquoted for ext in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '@2x', '@3x', '.resize')):
            continue
        match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted)
        email = match.group(0) if match else candidate['username'].strip()
        
        body = build_email_body(name)
        
        current_sent = already_sent_email + sent_count
        total_pending = total_targets - (idx - 1)
        cycle_pending = run_limit - (idx - 1)
        
        print(f"\n[{time.strftime('%H:%M:%S')}] [DB Total: {total_db_records} | Sent: {current_sent} | Pending: {total_pending} | Cycle Pending: {cycle_pending}] Sending email to {name} ({email})...")
        
        payload = sib_api_v3_sdk.SendSmtpEmail(
            to=[{"email": email}],
            sender={"name": sender_name, "email": sender_email},
            subject=SUBJECT,
            html_content=body,
        )
        
        try:
            result = api.send_transac_email(payload)
            message_id = getattr(result, "message_id", None) or getattr(result, "messageId", None)
            if message_id is None and isinstance(result, dict):
                message_id = result.get("messageId") or result.get("message_id")
            
            print(f"  [✓] Sent successfully! messageId: {message_id}")
            log_email_delivery(candidate_id, CAMPAIGN_NAME, sender_email, 'sent_email')
            brevo_tracker.record_success(sender_email)
            sent_count += 1
        except ApiException as error:
            print(f"  [X] Failed to send to {name} (API Error): {error}")
            log_email_delivery(candidate_id, CAMPAIGN_NAME, sender_email, 'failed_email', str(error))
            brevo_tracker.record_failure(sender_email)
            failed_count += 1
        except Exception as e:
            print(f"  [X] Failed to send to {name} (Error): {e}")
            log_email_delivery(candidate_id, CAMPAIGN_NAME, sender_email, 'failed_email', str(e))
            brevo_tracker.record_failure(sender_email)
            failed_count += 1
            
        # Delay between emails
        if idx < run_limit:
            delay = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)
            print(f"  [{time.strftime('%H:%M:%S')}] [Sleep] Waiting {delay} seconds before next email...")
            time.sleep(delay)
            
    print(f"\n[Run Complete] Emails Sent: {sent_count} | Failed: {failed_count}")

if __name__ == "__main__":
    print("=== PlacementHub Brevo Email Campaign Automation ===")
    init_db()
    
    # Campaign selection
    CAMPAIGN_NAME = select_or_create_campaign()
    
    # Display preview
    print(f"\n[Active Campaign] : {CAMPAIGN_NAME}")
    print(f"[Subject]         : {SUBJECT}")
    print("--------------------------------------------------")
    for line in MESSAGE_TEMPLATE.split("\n"):
        print(f"  {line}")
    print("--------------------------------------------------")
    
    try:
        api_key, sender_email, sender_name = load_brevo_config()
        print(f"[Brevo] Sender: {sender_name} <{sender_email}>")
    except Exception as e:
        print(f"[Error] Failed to load Brevo credentials: {e}")
        sys.exit(1)
        
    send_emails(api_key, sender_email, sender_name)
    print("==================================================")
