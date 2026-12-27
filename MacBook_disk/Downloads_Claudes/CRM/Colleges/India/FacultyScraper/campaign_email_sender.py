import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import ctypes
if sys.platform == "win32":
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        mode.value &= ~0x0040
        kernel32.SetConsoleMode(handle, mode)
    except:
        pass

import time
import sqlite3
import sys
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
import brevo_tracker
import json
import random
import argparse
import urllib.parse
import re
import urllib3.response
if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
    urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
    urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException
from project_paths import resolve_db_path

DB_FILE = resolve_db_path()
CAMPAIGN_NAME = None
CAMPAIGN_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config", "campaign_config.json")

def load_campaign_config():
    defaults = {
        "subject": "Guest Sessions for Students – Retd. IIT/IIM Industry Practitioner",
        "daily_limit": 290,
        "cycle_limit": 290,
        "owner_email": "sandeepjain200019@gmail.com",
        "monitor_email": "csgorama@gmail.com",
        "delay_batching": {
            "random_delay_min": 2,
            "random_delay_max": 5,
            "batch_size": 15,
            "break_min": 30,
            "break_max": 60
        }
    }
    if os.path.exists(CAMPAIGN_CONFIG_PATH):
        try:
            with open(CAMPAIGN_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                for k, v in data.items():
                    if k == "delay_batching" and isinstance(v, dict):
                        defaults["delay_batching"].update(v)
                    else:
                        defaults[k] = v
        except Exception as e:
            print(f"[Warning] Error reading campaign_config.json: {e}")
    return defaults

_cfg = load_campaign_config()
SUBJECT = _cfg.get("subject", "Guest Sessions for Students – Retd. IIT/IIM Industry Practitioner")
DAILY_LIMIT = _cfg.get("daily_limit", 290)
CYCLE_LIMIT = _cfg.get("cycle_limit", 580)
OWNER_EMAIL = _cfg.get("owner_email", "sandeepjain200019@gmail.com")
MONITOR_EMAIL = _cfg.get("monitor_email", "csgorama@gmail.com")

_batch_cfg = _cfg.get("delay_batching", {})
RANDOM_DELAY_MIN = _batch_cfg.get("random_delay_min", 2)
RANDOM_DELAY_MAX = _batch_cfg.get("random_delay_max", 5)
BATCH_SIZE = _batch_cfg.get("batch_size", 15)
BREAK_MIN = _batch_cfg.get("break_min", 30)
BREAK_MAX = _batch_cfg.get("break_max", 60)

BREVO_ACCOUNTS_DIR = r"/Users/sandeepjain/Downloads/Claudes/Brevo/Brevo"
MAIL_CONFIG_PATH = r"/Users/sandeepjain/Downloads/Claudes/investment/config/mail_config.json"
MAIL_CONFIG_LCL_PATH = r"/Users/sandeepjain/Downloads/Claudes/investment/config/mail_config_lcl.json"

def load_brevo_configs():
    valid_configs = []
    seen_emails = set()
    
    def add_config_file(path, default_name):
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                try:
                    data = json.load(f)
                    brevo = data.get("brevo", {})
                    api_key = brevo.get("api_key", "").strip()
                    sender = brevo.get("sender", {})
                    sender_email = sender.get("email", "").strip()
                    sender_name = sender.get("name", "Sandeep Jain").strip()
                    if api_key and sender_email and api_key != "YOUR_API_KEY_HERE":
                        if sender_email.lower() not in seen_emails:
                            seen_emails.add(sender_email.lower())
                            valid_configs.append({
                                'name': default_name or sender_email,
                                'api_key': api_key,
                                'sender_email': sender_email,
                                'sender_name': sender_name,
                                'daily_limit': DAILY_LIMIT
                            })
                except Exception:
                    pass

    # 1. Scan Brevo accounts directory (/Users/sandeepjain/Downloads/Claudes/Brevo/Brevo)
    if os.path.exists(BREVO_ACCOUNTS_DIR):
        for entry in sorted(os.listdir(BREVO_ACCOUNTS_DIR)):
            full_path = os.path.join(BREVO_ACCOUNTS_DIR, entry)
            if os.path.isdir(full_path):
                cfg_path = os.path.join(full_path, "mail_config.json")
                if os.path.exists(cfg_path):
                    add_config_file(cfg_path, entry)
                    
    # 1b. Scan College_Only Brevo accounts directory
    COLLEGE_ONLY_DIR = r"/Users/sandeepjain/Downloads/Claudes/Brevo/College_Only"
    if os.path.exists(COLLEGE_ONLY_DIR):
        for entry in sorted(os.listdir(COLLEGE_ONLY_DIR)):
            full_path = os.path.join(COLLEGE_ONLY_DIR, entry)
            if os.path.isdir(full_path):
                cfg_path = os.path.join(full_path, "mail_config.json")
                if os.path.exists(cfg_path):
                    add_config_file(cfg_path, entry)
                    
    # 2. Add legacy config paths if not already loaded
    add_config_file(MAIL_CONFIG_PATH, 'Default')
    add_config_file(MAIL_CONFIG_LCL_PATH, 'lawcarelegal (.lcl)')
    
    if not valid_configs:
        raise FileNotFoundError(f"No valid Brevo mail configs found in {BREVO_ACCOUNTS_DIR} or fallback paths.")
        
    return valid_configs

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
            account_name TEXT,
            FOREIGN KEY(faculty_id) REFERENCES faculty_emails(id)
        )
    """)
    
    try:
        cursor.execute("ALTER TABLE campaign_deliveries ADD COLUMN account_name TEXT")
        cursor.execute("UPDATE campaign_deliveries SET account_name = 'Default' WHERE account_name IS NULL")
    except sqlite3.OperationalError:
        pass
        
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

def get_sent_today_count(account_name, sender_email=None):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    target_sender = sender_email or account_name
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE status = 'sent_email' 
          AND date(sent_time, '-5 hours', '-30 minutes') = date('now', 'localtime', '-5 hours', '-30 minutes')
          AND (account_name = ? OR account_name = ? OR sender_email = ?)
    """, (account_name, target_sender, target_sender))
    local_count = cursor.fetchone()[0]
    conn.close()
    
    tracker_status = brevo_tracker.get_status(target_sender)
    return max(local_count, tracker_status['sent_today'])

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

    # Role / name noise kept for campaign (on top of shared allowlist).
    ignore_exact_locals = [
        'admin', 'it', 'support', 'system', 'root', 'helpdesk', 'email', 'name',
        'username', 'user', 'server', 'hello', 'hi', 'sales', 'hr', 'careers',
        'jobs', 'billing', 'accounts', 'media', 'press', 'library', 'alumni',
        'student', 'scorecard', 'technical', 'tech', 'developer', 'devops',
        'webmaster', 'webadmin', 'sysadmin',
    ]
    ignore_name_substrings = ['scorecard']

    import urllib.parse
    import re
    ASSET_EXTENSIONS = (
        '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.bmp', '.ico', '.tiff', '.tif',
        '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.pdf', '.zip', '.mp4', '.mp3',
        '@2x', '@3x', '@1x', '.resize'
    )
    from urllib.parse import urlparse
    from email_extract import is_allowed_contact_email

    valid_rows = []
    for r in rows:
        raw_email = r['email'] or ''
        unquoted = urllib.parse.unquote(raw_email).strip().lower()
        if any(ext in unquoted for ext in ASSET_EXTENSIONS):
            continue
        match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted)
        if not match:
            continue
        email_lower = match.group(0)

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

        # Same rule as Nasscom: only college/edu, gmail/yahoo, or this college's domain.
        if not is_allowed_contact_email(email_lower, site_host=site_host):
            continue
        if local_part in ignore_exact_locals:
            continue
        if any(sub in name_lower for sub in ignore_name_substrings):
            continue

        valid_rows.append(r)

    return valid_rows

def log_email_delivery(faculty_id, campaign_name, sender_email, status, error_msg=None, account_name='Default'):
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
            SET sender_email = ?, status = ?, sent_time = ?, error_message = ?, account_name = ? 
            WHERE id = ?
        """, (sender_email, status, sent_time, error_msg, account_name, row[0]))
    else:
        cursor.execute("""
            INSERT INTO campaign_deliveries (faculty_id, campaign_name, sender_email, status, sent_time, error_message, account_name)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (faculty_id, campaign_name, sender_email, status, sent_time, error_msg, account_name))
        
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

def send_single_email(api, email, name, sender_email, sender_name, subject, html_content, faculty_id, campaign_name, account_name, bcc_email=None):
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

    to_obj = [sib_api_v3_sdk.SendSmtpEmailTo(email=email, name=display_name or None)]
    sender_obj = sib_api_v3_sdk.SendSmtpEmailSender(name=sender_name, email=sender_email)
    kwargs = {
        "to": to_obj,
        "sender": sender_obj,
        "subject": subject,
        "html_content": html_content,
    }
    
    if bcc_email:
        kwargs["bcc"] = [sib_api_v3_sdk.SendSmtpEmailBcc(email=bcc_email)]

    payload = sib_api_v3_sdk.SendSmtpEmail(**kwargs)
    try:
        result = api.send_transac_email(payload)
        message_id = getattr(result, "message_id", None) or getattr(result, "messageId", None)
        if message_id is None and isinstance(result, dict):
            message_id = result.get("messageId") or result.get("message_id")
        bcc_note = f" (BCC {bcc_email})" if bcc_email else ""
        print(f"  [✓] Sent successfully to {email}{bcc_note}! messageId: {message_id}")
        log_email_delivery(faculty_id, campaign_name, sender_email, 'sent_email', None, account_name)
        brevo_tracker.record_success(sender_email)
        return True
    except ApiException as error:
        print(f"  [X] Failed to send to {email} (API Error): {error}")
        log_email_delivery(faculty_id, campaign_name, sender_email, 'failed_email', str(error), account_name)
        brevo_tracker.record_failure(sender_email)
        return False
    except Exception as e:
        print(f"  [X] Failed to send to {email} (Error): {e}")
        log_email_delivery(faculty_id, campaign_name, sender_email, 'failed_email', str(e), account_name)
        brevo_tracker.record_failure(sender_email)
        return False

def make_brevo_api(config):
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = config["api_key"]
    return sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))


def send_emails(configs, is_dry_run):
    targets = get_target_candidates(CAMPAIGN_NAME)
    total_targets = len(targets)
    
    if total_targets == 0:
        print("[Status] No pending candidates left to email for this campaign!")
        return

    print("\n[Brevo Accounts Summary]")
    total_available_quota = 0
    for conf in configs:
        sent_today = get_sent_today_count(conf['name'], conf['sender_email'])
        limit = conf.get('daily_limit', DAILY_LIMIT)
        rem = max(0, limit - sent_today)
        conf['sent_today'] = sent_today
        conf['remaining_today'] = rem
        total_available_quota += rem
        print(f"  - Account: {conf['name']} ({conf['sender_email']}) | Sent Today: {sent_today}/{limit} | Remaining: {rem}")

    if total_available_quota <= 0:
        print("\n[Limit Reached] Daily limit (250) reached for all available Brevo accounts.")
        return

    active_config = None
    for conf in configs:
        if conf['remaining_today'] > 0:
            active_config = conf
            break
            
    if not active_config:
        print("\n[Limit Reached] Daily limit reached for all available Brevo accounts.")
        return
        
    sender_email = active_config['sender_email']
    sender_name = active_config['sender_name']
    account_name = active_config['name']
    print(f"\n[Active Account] Using: {account_name} ({sender_email})")
    
    api = make_brevo_api(active_config)

    if is_dry_run:
        print(f"\n[DRY RUN] Sending test email to {OWNER_EMAIL} with BCC {MONITOR_EMAIL}...")
        body = build_email_body("Sandeep Jain")
        send_single_email(
            api, OWNER_EMAIL, "Sandeep Jain (Owner)", sender_email, sender_name,
            SUBJECT + " [DRY RUN]", body, -1, "dry_run", account_name,
            bcc_email=MONITOR_EMAIL
        )
        print("[DRY RUN] Complete.")
        return
        
    print(f"[Status] Found {total_targets} candidates to email.")
    run_limit = min(total_available_quota, total_targets, CYCLE_LIMIT)
    print(f"[Status] Can send up to {run_limit} emails in this cycle across available Brevo accounts.")
    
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
            
    if len(selected_targets) < run_limit:
        needed = run_limit - len(selected_targets)
        selected_targets.extend(skipped_targets[:needed])

    current_idx = 1

    for candidate in selected_targets:
        if active_config['remaining_today'] <= 0 or brevo_tracker.get_status(sender_email)['consecutive_failures'] >= 3:
            if brevo_tracker.get_status(sender_email)['consecutive_failures'] >= 3:
                print(f"\n[Failure Limit Reached] Account {active_config['name']} had 3 consecutive failures. Looking for next account...")
            else:
                print(f"\n[Limit Reached] Account {active_config['name']} reached daily limit ({active_config['daily_limit']}). Looking for next account...")
            
            next_config = None
            for conf in configs:
                st = get_sent_today_count(conf['name'], conf['sender_email'])
                lim = conf.get('daily_limit', DAILY_LIMIT)
                conf['remaining_today'] = max(0, lim - st)
                if conf['remaining_today'] > 0:
                    next_config = conf
                    break
            
            if not next_config:
                print(f"\n[Limit Reached] Reached daily limit constraint for all Brevo accounts ({sent_count} sent this run). Exiting.")
                break
                
            active_config = next_config
            sender_email = active_config['sender_email']
            sender_name = active_config['sender_name']
            account_name = active_config['name']
            api = make_brevo_api(active_config)
            print(f"\n[Account Switch] Now using Brevo account: {account_name} ({sender_email})")

        if current_idx > 1 and (current_idx - 1) % BATCH_SIZE == 0:
            break_duration = random.randint(BREAK_MIN, BREAK_MAX)
            print(f"\n[{time.strftime('%H:%M:%S')}] [Break] Sent {current_idx - 1} emails in this session. Pausing for {break_duration} seconds...")
            time.sleep(break_duration)
            print(f"[{time.strftime('%H:%M:%S')}] [Break] Resuming...\n")
            
        faculty_id = candidate['id']
        raw_e = candidate['email'] or ''
        unquoted_e = urllib.parse.unquote(raw_e).strip().lower()
        match_e = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted_e)
        email = match_e.group(0) if match_e else candidate['email'].strip()
        name = 'Professor'
        
        print(f"\n[{time.strftime('%H:%M:%S')}] [Progress: {current_idx}/{len(selected_targets)}] Sending email to {name} ({email}) via {account_name}...")
        
        bcc_address = None
        if not monitor_bcc_sent:
            bcc_address = MONITOR_EMAIL
            print(f"  [BCC] Including {bcc_address} on this email (account: {account_name})...")

        body = build_email_body(name)
        if send_single_email(
            api, email, name, sender_email, sender_name, SUBJECT, body,
            faculty_id, CAMPAIGN_NAME, account_name, bcc_email=bcc_address
        ):
            sent_count += 1
            active_config['remaining_today'] -= 1
            active_config['sent_today'] += 1
            if bcc_address:
                monitor_bcc_sent = True
        else:
            failed_count += 1
            
        if current_idx < len(selected_targets):
            delay = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)
            print(f"  [{time.strftime('%H:%M:%S')}] [Sleep] Waiting {delay} seconds before next email...")
            time.sleep(delay)
            
        current_idx += 1
        
    if not monitor_bcc_sent:
        print(f"\n[WARNING] No successful faculty email was BCCd to {MONITOR_EMAIL} this cycle.")
    print(f"\n[Run Complete] Emails Sent: {sent_count} | Failed: {failed_count}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Faculty Email Campaign Sender via Brevo")
    parser.add_argument("--dry-run", action="store_true", help="Send a single test email to the owner email.")
    args = parser.parse_args()

    print("=== PlacementHub Brevo Email Campaign Automation ===")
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
        configs = load_brevo_configs()
    except Exception as e:
        print(f"[Error] Failed to load Brevo credentials: {e}")
        sys.exit(1)
        
    send_emails(configs, args.dry_run)
    print("==================================================")
