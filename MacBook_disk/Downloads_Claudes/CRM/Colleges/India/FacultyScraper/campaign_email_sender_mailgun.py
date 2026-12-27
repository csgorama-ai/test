import os
import sys
import time
import sqlite3
import json
import random
import argparse
import requests
from project_paths import resolve_db_path

DB_FILE = resolve_db_path()
CAMPAIGN_NAME = None
SUBJECT = "Guest Sessions for Students – Retd. IIT/IIM Industry Practitioner"
DAILY_LIMIT = 90
CYCLE_LIMIT = 100

MAIL_CONFIG_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper/configmailgun/mailgun_config.json"
OWNER_EMAIL = "sandeepjain200019@gmail.com"
MONITOR_EMAIL = "csgorama@gmail.com"

RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 5
BATCH_SIZE = 15
BREAK_MIN = 30
BREAK_MAX = 60

def load_mailgun_config():
    if not os.path.exists(MAIL_CONFIG_PATH):
        raise FileNotFoundError(f"Mailgun config not found at: {MAIL_CONFIG_PATH}")
    
    with open(MAIL_CONFIG_PATH, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    mailgun = config.get("mailgun", {})
    api_key = mailgun.get("api_key", "").strip()
    domain = mailgun.get("domain", "").strip()
    sender = mailgun.get("sender", {})
    sender_email = sender.get("email", "").strip()
    sender_name = sender.get("name", "Mailgun Sandbox").strip()
    
    if not api_key:
        raise ValueError("API key not found in Mailgun config.")
    if not domain:
        raise ValueError("Domain not found in Mailgun config.")
        
    return api_key, domain, sender_email, sender_name

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # We use the existing faculty_emails table for candidates
    # Create campaigns and campaign_deliveries tables
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT UNIQUE NOT NULL,
            description TEXT,
            created_at  TEXT,
            status      TEXT DEFAULT 'active'
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaign_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            faculty_id INTEGER,
            campaign_name TEXT,
            sender_email TEXT,
            status TEXT,
            sent_time TEXT,
            error_message TEXT,
            FOREIGN KEY(faculty_id) REFERENCES faculty_emails(id)
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ignore_list (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO campaigns (name, description, created_at, status)
            VALUES (?, ?, date('now'), 'active')
        """, ("faculty_outreach_1", "Faculty Outreach Campaign"))
    except Exception:
        pass
    
    conn.commit()
    conn.close()

def list_campaigns_with_stats():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM campaigns ORDER BY created_at DESC")
    campaigns = cursor.fetchall()
    
    total_candidates = cursor.execute("SELECT COUNT(*) FROM faculty_emails").fetchone()[0]
    
    result = []
    for c in campaigns:
        name = c['name']
        email_sent = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND status = 'sent_email'
        """, (name,)).fetchone()[0]
        remaining = total_candidates - email_sent
        result.append({
            'id': c['id'], 'name': name, 'description': c['description'],
            'status': c['status'], 'created_at': c['created_at'],
            'email_sent': email_sent,
            'total': total_candidates, 'remaining_email': remaining
        })
    conn.close()
    return result

def select_or_create_campaign():
    campaigns = list_campaigns_with_stats()
    
    print("\n" + "=" * 65)
    print(" CAMPAIGN SELECTION")
    print("=" * 65)
    
    if campaigns:
        for i, c in enumerate(campaigns, 1):
            status_tag = f"[{c['status'].upper()}]"
            print(f"  {i}. {c['name']} {status_tag}")
            print(f"       {c['description'] or ''}")
            print(f"       Email: {c['email_sent']} sent | Remaining Email: {c['remaining_email']}")
    else:
        print("  (No campaigns found)")
    
    new_opt = len(campaigns) + 1
    print(f"  {new_opt}. [Create new campaign]")
    print("=" * 65)
    
    try:
        choice = input(f"Select campaign (1-{new_opt}) [Default: 1]: ").strip()
        if not choice:
            choice = "1"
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

def get_sent_today_count():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE status = 'sent_email' 
          AND date(sent_time) = date('now', 'localtime')
    """)
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_target_candidates(campaign_name):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT f.*, c.web_url AS college_web_url
        FROM faculty_emails f
        LEFT JOIN colleges c ON c.aishe_code = f.aishe_code
        WHERE TRIM(f.email) NOT IN (SELECT TRIM(email) FROM ignore_list WHERE email IS NOT NULL)
          AND TRIM(LOWER(f.email)) NOT IN (
              SELECT TRIM(LOWER(e.email)) FROM campaign_deliveries d
              JOIN faculty_emails e ON d.faculty_id = e.id
              WHERE d.campaign_name = ?
                AND d.status = 'sent_email'
          )
        GROUP BY TRIM(LOWER(f.email))
        ORDER BY f.id ASC
    """, (campaign_name,))
    rows = cursor.fetchall()
    conn.close()

    ignore_exact_locals = [
        'admin', 'it', 'support', 'system', 'root', 'helpdesk', 'email', 'name',
        'username', 'user', 'server', 'hello', 'hi', 'sales', 'hr', 'careers',
        'jobs', 'billing', 'accounts', 'media', 'press', 'library', 'alumni',
        'student', 'scorecard', 'technical', 'tech', 'developer', 'devops',
        'webmaster', 'webadmin', 'sysadmin',
    ]
    ignore_name_substrings = ['scorecard']

    from urllib.parse import urlparse
    from email_extract import is_allowed_contact_email

    valid_rows = []
    for r in rows:
        email_lower = (r['email'] or '').lower().strip()
        name_lower = (r['name'] or '').lower()
        parts = email_lower.split('@')
        if len(parts) != 2:
            continue
        local_part = parts[0]

        site_host = None
        web_url = r['college_web_url'] if 'college_web_url' in r.keys() else None
        if web_url:
            raw = web_url.strip()
            if raw and '://' not in raw:
                raw = 'http://' + raw
            try:
                site_host = urlparse(raw).netloc
            except Exception:
                site_host = None

        if not is_allowed_contact_email(email_lower, site_host=site_host):
            continue
        if local_part in ignore_exact_locals:
            continue
        if any(sub in name_lower for sub in ignore_name_substrings):
            continue

        valid_rows.append(r)

    return valid_rows

def log_email_delivery(faculty_id, campaign_name, sender_email, status, error_msg=None):
    if faculty_id == -1: # dummy faculty id for owner self-email
        return
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    sent_time = time.strftime("%Y-%m-%d %H:%M:%S") if status == 'sent_email' else None
    
    cursor.execute("""
        SELECT id FROM campaign_deliveries 
        WHERE faculty_id = ? AND campaign_name = ?
    """, (faculty_id, campaign_name))
    row = cursor.fetchone()
    
    if row:
        cursor.execute("""
            UPDATE campaign_deliveries 
            SET sender_email = ?, status = ?, sent_time = ?, error_message = ? 
            WHERE id = ?
        """, (sender_email, status, sent_time, error_msg, row[0]))
    else:
        cursor.execute("""
            INSERT INTO campaign_deliveries (faculty_id, campaign_name, sender_email, status, sent_time, error_message)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (faculty_id, campaign_name, sender_email, status, sent_time, error_msg))
        
    conn.commit()
    conn.close()

def build_email_body(name=""):
    body = """<p>Dear Sir/Ma’am,</p>

<p>I am writing to explore the possibility of contributing as an Online Guest Faculty / <strong>Industry Practitioner</strong> for your students. Having spent over 30 years in technology and business leadership, I am keen to bridge the gap between academic learning and real-world industry practices by sharing practical insights with students.</p>

<p>I would be interested in conducting interactive online sessions via <strong>Google Meet</strong> on topics that combine practical industry experience with current business and technology trends, including:</p>

<ul>
  <li><strong>Project</strong> Management – practical approaches to planning, execution, team coordination and delivery</li>
  <li><strong>Generative</strong> AI – practical applications of GenAI in business, productivity and technology</li>
  <li><strong>Successful</strong> Business Models – understanding how successful businesses build, scale and monetize their products/services</li>
  <li><strong>Entrepreneurship</strong> – ideation, validation, execution, challenges and building a sustainable business</li>
</ul>

<p>I would be happy to conduct the sessions online on Tuesdays, with the following time slots:</p>

<p style="margin-left: 20px;">3:00 PM – 4:00 PM</p>

<p>The sessions can be structured around practical examples, case studies, discussions and interactive exercises so that students gain exposure beyond conventional academic learning.</p>

<p>If this is of interest, I would be happy to discuss the possibility of conducting a guest <strong>lecture</strong> or a short series of sessions based on your academic requirements. Please refer to my profile in the mail signature for my experience details.</p>

<p>If you plan to discuss this proposal, please do include your contact number/details in your reply so we can connect smoothly.</p>

<p>I look forward to hearing from you.</p>

<br>
<p>Best regards,<br>
<strong>Sandeep Jain</strong><br>
<strong>9860090620</strong><br>
<a href="mailto:placementhubsupport+1@gmail.com" style="color: #0000ee;">placementhubsupport+1@gmail.com</a><br>
<a href="http://www.linkedin.com/in/jain35" style="color: #0000ee;">http://www.linkedin.com/in/jain35</a><br>
<a href="https://jainsandeep729.wixsite.com/website" style="color: #0000ee;">https://jainsandeep729.wixsite.com/website</a><br>
<a href="https://www.internsafar.com" style="color: #0000ee;">https://www.internsafar.com</a></p>

<p><a href="https://placementhub.online/#resources" style="color: #0000ee;">PlacementHub — Beyond Placements. Building Industry-Ready Talent</a></p>"""
    return body

def send_single_email(api_key, domain, email, name, sender_email, sender_name, subject, html_content, faculty_id, campaign_name, bcc_email=None):
    # Prefix the 'To' display name with Prof. if it's a real name
    display_name = ""
    if name and name != "Sandeep Jain (Owner)":
        if name.lower().startswith("prof") or name.lower().startswith("dr"):
            display_name = name
        elif name.lower() == "professor":
            display_name = "Professor"
        else:
            display_name = f"Prof. {name}"
    elif name == "Sandeep Jain (Owner)":
        display_name = name

    to_addr = f"{display_name} <{email}>" if display_name else email
    from_addr = f"{sender_name} <{sender_email}>"
    url = f"https://api.mailgun.net/v3/{domain}/messages"
    
    data_payload = {
        "from": from_addr,
        "to": to_addr,
        "subject": subject,
        "html": html_content
    }
    if bcc_email:
        data_payload["bcc"] = bcc_email

    try:
        response = requests.post(
            url,
            auth=("api", api_key),
            data=data_payload
        )
        if response.status_code == 200:
            result = response.json()
            message_id = result.get('id')
            print(f"  [✓] Sent successfully to {email}! messageId: {message_id}")
            log_email_delivery(faculty_id, campaign_name, sender_email, 'sent_email')
            return True
        else:
            print(f"  [X] Failed to send to {email} (API Error): {response.status_code} {response.text}")
            log_email_delivery(faculty_id, campaign_name, sender_email, 'failed_email', f"HTTP {response.status_code}: {response.text}")
            return False
    except Exception as e:
        print(f"  [X] Failed to send to {email} (Error): {e}")
        log_email_delivery(faculty_id, campaign_name, sender_email, 'failed_email', str(e))
        return False

def send_emails(api_key, domain, sender_email, sender_name, is_dry_run):
    if is_dry_run:
        print(f"\n[DRY RUN] Sending test email to {OWNER_EMAIL}...")
        body = build_email_body("Sandeep Jain")
        send_single_email(api_key, domain, OWNER_EMAIL, "Sandeep Jain (Owner)", sender_email, sender_name, SUBJECT + " [DRY RUN]", body, -1, "dry_run")
        print("[DRY RUN] Complete.")
        return

    targets = get_target_candidates(CAMPAIGN_NAME)
    total_targets = len(targets)
    
    if total_targets == 0:
        print("[Status] No pending candidates left to email for this campaign!")
        return
        
    sent_today = get_sent_today_count()
    remaining_limit = DAILY_LIMIT - sent_today
    
    print(f"[Status] Found {total_targets} candidates to email.")
    print(f"[Status] Daily limit: {DAILY_LIMIT} emails")
    print(f"[Status] Already sent today: {sent_today} emails")
    
    if remaining_limit <= 0:
        print(f"\n[Limit Reached] Daily limit of {DAILY_LIMIT} emails has already been reached today.")
        return
        
    run_limit = min(remaining_limit, total_targets, CYCLE_LIMIT)
    print(f"[Status] Can send up to {run_limit} emails in this cycle (Daily remaining: {remaining_limit}).")
    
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
        
    sent_count = 0
    failed_count = 0

    # BCC MONITOR_EMAIL on the first faculty email of the cycle (all accounts, including .lcl).
    # Also send an explicit To: MONITOR_EMAIL copy at cycle start — Brevo .lcl has been
    # dropping BCC deliveries even when the API call succeeds.
    monitor_bcc_sent = False
    
    selected_targets = []
    skipped_targets = []
    used_aishe_codes = set()
    
    for candidate in targets:
        aishe_code = candidate['aishe_code']
        if aishe_code and aishe_code in used_aishe_codes:
            skipped_targets.append(candidate)
        else:
            if aishe_code:
                used_aishe_codes.add(aishe_code)
            selected_targets.append(candidate)
            
        if len(selected_targets) == run_limit:
            break
            
    # If we don't have enough unique-college targets to hit the limit, fill the rest with duplicates
    if len(selected_targets) < run_limit:
        needed = run_limit - len(selected_targets)
        selected_targets.extend(skipped_targets[:needed])

    current_idx = 1

    for candidate in selected_targets:
        if current_idx > run_limit:
            print(f"\n[Limit Reached] Reached daily limit constraint ({run_limit} emails). Exiting.")
            break
            
        if current_idx > 1 and (current_idx - 1) % BATCH_SIZE == 0:
            break_duration = random.randint(BREAK_MIN, BREAK_MAX)
            print(f"\n[{time.strftime('%H:%M:%S')}] [Break] Sent {current_idx - 1} emails in this session. Pausing for {break_duration} seconds...")
            time.sleep(break_duration)
            print(f"[{time.strftime('%H:%M:%S')}] [Break] Resuming...\n")
            
        faculty_id = candidate['id']
        email = candidate['email'].strip()
        # User requested universal change: ALWAYS assume name is blank to avoid junk database names.
        # This will force the email to use the safe "Dear Professor," salutation universally.
        name = 'Professor'
        
        print(f"\n[{time.strftime('%H:%M:%S')}] [Pending in cycle: {run_limit - (current_idx - 1)}] Sending email to {name} ({email})...")
        
        bcc_address = None
        if not monitor_bcc_sent:
            bcc_address = MONITOR_EMAIL
            print(f"  [BCC] Including {bcc_address} as BCC for cycle monitoring...")

        body = build_email_body(name)
        if send_single_email(api_key, domain, email, name, sender_email, sender_name, SUBJECT, body, faculty_id, CAMPAIGN_NAME, bcc_email=bcc_address):
            sent_count += 1
            if bcc_address:
                monitor_bcc_sent = True
        else:
            failed_count += 1
            # Keep trying BCC on the next faculty email if this attempt failed
            
        if current_idx < run_limit:
            delay = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)
            print(f"  [{time.strftime('%H:%M:%S')}] [Sleep] Waiting {delay} seconds before next email...")
            time.sleep(delay)
            
        current_idx += 1
        
    print(f"\n[Run Complete] Emails Sent: {sent_count} | Failed: {failed_count}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Faculty Email Campaign Sender via Mailgun")
    parser.add_argument("--dry-run", action="store_true", help="Send a single test email to the owner email.")
    args = parser.parse_args()

    print("=== PlacementHub Mailgun Email Campaign Automation ===")
    init_db()
    
    if not args.dry_run:
        CAMPAIGN_NAME = select_or_create_campaign()
    else:
        CAMPAIGN_NAME = "dry_run"
    
    print(f"\n[Active Campaign] : {CAMPAIGN_NAME}")
    print(f"[Subject]         : {SUBJECT}")
    print("--------------------------------------------------")
    print("  " + "\n  ".join(build_email_body("[Name]").split("\n")))
    print("--------------------------------------------------")
    
    try:
        api_key, domain, sender_email, sender_name = load_mailgun_config()
        print(f"[Mailgun] Sender: {sender_name} <{sender_email}> (Domain: {domain})")
    except Exception as e:
        print(f"[Error] Failed to load Mailgun credentials: {e}")
        sys.exit(1)
        
    send_emails(api_key, domain, sender_email, sender_name, args.dry_run)
    print("==================================================")
