
# Disable Windows Console QuickEdit mode to prevent clicks from pausing execution
import sys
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

import os
import sys
import time
import sqlite3
import json
import random
import argparse
import urllib.parse
import re
import datetime

# Fix urllib3 v2 compatibility
import urllib3.response
if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
    urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
    urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

import sib_api_v3_sdk
from sib_api_v3_sdk.rest import ApiException

# Load Brevo tracker
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
import brevo_tracker

# Shared never-mail list (responders are excluded from every job campaign)
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/elasticmail")
from do_not_email import refresh_and_load_exclude_always, is_company_blocked

# Databases
H1B_DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db"
IMMIGRATION_DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/db/immigration.db"
STAFFING_DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/db/staffing_usa.db"

BREVO_ACCOUNTS_DIR = r"/Users/sandeepjain/Downloads/Claudes/Brevo/Brevo"

# Default Parameters
SUBJECT = "IT Program Management Leader – Exploring International Scaling Opportunities (GCC)"
DAILY_LIMIT = 290
CYCLE_LIMIT = 580
MONITOR_EMAIL = "csgorama@gmail.com"

RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 5
BATCH_SIZE = 15
BREAK_MIN = 30
BREAK_MAX = 60

def init_tracking_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            company_name TEXT,
            from_profile TEXT,
            subject TEXT,
            status TEXT,
            error_message TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            message_id TEXT
        )
    """)
    conn.commit()

def load_brevo_configs():
    valid_configs = []
    seen_emails = set()
    
    if os.path.exists(BREVO_ACCOUNTS_DIR):
        for entry in sorted(os.listdir(BREVO_ACCOUNTS_DIR)):
            full_path = os.path.join(BREVO_ACCOUNTS_DIR, entry)
            if os.path.isdir(full_path):
                cfg_path = os.path.join(full_path, "mail_config.json")
                if os.path.exists(cfg_path):
                    try:
                        with open(cfg_path, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            brevo = data.get("brevo", {})
                            api_key = brevo.get("api_key", "").strip()
                            sender = brevo.get("sender", {})
                            sender_email = sender.get("email", "").strip()
                            sender_name = sender.get("name", "Sandeep Jain").strip()
                            
                            if api_key and sender_email and api_key != "YOUR_API_KEY_HERE":
                                if sender_email not in seen_emails:
                                    seen_emails.add(sender_email)
                                    tracker_status = brevo_tracker.get_status(sender_email)
                                    sent_today = tracker_status['sent_today']
                                    consec_fail = tracker_status['consecutive_failures']
                                    
                                    valid_configs.append({
                                        'name': entry,
                                        'api_key': api_key,
                                        'sender_email': sender_email,
                                        'sender_name': sender_name,
                                        'daily_limit': DAILY_LIMIT,
                                        'sent_today': sent_today,
                                        'remaining_today': max(0, DAILY_LIMIT - sent_today),
                                        'consecutive_failures': consec_fail
                                    })
                    except Exception:
                        pass
    return valid_configs

def make_brevo_api(conf):
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key['api-key'] = conf['api_key']
    return sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

ASSET_EXTENSIONS = (
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.bmp', '.ico', '.tiff', '.tif',
    '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.pdf', '.zip', '.mp4', '.mp3',
    '@2x', '@3x', '@1x', '.resize'
)

GENERIC_ROLE_KEYWORDS = (
    'privacy', 'support', 'sales', 'admin', 'administrator',
    'helpdesk', 'service', 'servicedesk', 'techsupport', 'itsupport', 'sysadmin',
    'webmaster', 'postmaster', 'hostmaster', 'abuse', 'noc', 'root', 'security',
    'compliance', 'billing', 'accounts', 'media', 'press', 'library', 'alumni',
    'student', 'scorecard', 'technical', 'tech', 'developer', 'devops', 'webadmin',
    'wordpress', 'feedback', 'inquiry', 'enquiry', 'office', 'general', 'marketing',
    'customerservice', 'customercare', 'help'
)

def clean_email(raw_email):
    if not raw_email:
        return ""
    unquoted = urllib.parse.unquote(raw_email).strip().lower()
    
    # Reject strings containing image/asset extensions
    for ext in ASSET_EXTENSIONS:
        if ext in unquoted:
            return ""

    match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted)
    if not match:
        return ""
        
    email = match.group(0)
    local_part = email.split('@')[0]
    
    # Reject generic role local parts (privacy, support, sales, info, contact, etc.)
    for kw in GENERIC_ROLE_KEYWORDS:
        if kw in local_part:
            return ""

    if len(email) > 80 or len(local_part) > 60:
        return ""
        
    return email

def get_h1b_candidates(run_limit):
    conn = sqlite3.connect(H1B_DB_PATH)
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    # Exclude already sent emails
    already_sent = set()
    for row in cursor.execute("SELECT LOWER(TRIM(email)) FROM email_sent WHERE status = 'sent' AND email IS NOT NULL"):
        already_sent.add(row[0])
    already_sent |= refresh_and_load_exclude_always()

    candidates = []
    seen = set()

    # 1. Fetch from us_h1b_employers.db company_emails
    for r in cursor.execute("SELECT email, company_name, website FROM company_emails WHERE email IS NOT NULL"):
        e = clean_email(r['email'])
        if e and e not in already_sent and e not in seen and not is_company_blocked(e):
            seen.add(e)
            candidates.append({'email': e, 'company_name': r['company_name'] or 'Your Company', 'website': r['website'] or ''})
            if len(candidates) >= run_limit * 2:
                break

    # 2. Fetch from us_h1b_employers.db h1b_employers if needed
    if len(candidates) < run_limit * 2:
        for r in cursor.execute("SELECT email, employer_name AS company_name, website FROM h1b_employers WHERE email IS NOT NULL AND email != ''"):
            e = clean_email(r['email'])
            if e and e not in already_sent and e not in seen and not is_company_blocked(e):
                seen.add(e)
                candidates.append({'email': e, 'company_name': r['company_name'] or 'Your Company', 'website': r['website'] or ''})
                if len(candidates) >= run_limit * 2:
                    break

    conn.close()
    return candidates

def record_sent_status(email, company_name, from_profile, subject, status, error_message=None, message_id=None):
    conn = sqlite3.connect(H1B_DB_PATH)
    init_tracking_db(conn)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO email_sent (email, company_name, from_profile, subject, status, error_message, message_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message, message_id))
    conn.commit()
    conn.close()

def build_email_body(company_name=""):
    c_name = company_name if company_name and company_name != 'Your Company' else 'your organization'
    body = f"""<p>Dear Leadership Team at {c_name},</p>

<p>I am writing to express my interest in senior IT leadership, Program/Project Management, and Delivery Director opportunities within your organization.</p>

<p>With over 30 years of IT experience leading large-scale enterprise programs, cross-functional engineering teams, and international scaling initiatives, I specialize in driving operational excellence, digital transformation, and complex technical project delivery.</p>

<p><strong>Key Highlights of My Leadership Profile:</strong></p>
<ul>
  <li><strong>GCC Leadership &amp; Setup:</strong> IT Program Management Leader – Experienced in setting up, leading, and scaling Global Capability Centers (GCCs) and driving international expansion.</li>
  <li><strong>30+ Years Industry Leadership:</strong> Proven track record in IT Program Management, Enterprise Architecture, and Global Delivery.</li>
  <li><strong>International Scaling &amp; Execution:</strong> Extensive experience expanding technical operations, building high-performing teams, and managing multi-million-dollar tech budgets.</li>
  <li><strong>Emerging Tech Integration:</strong> Driving practical applications of Generative AI, Cloud Infrastructure, and Agile DevOps in enterprise environments.</li>
</ul>

<p>If your team is looking for experienced leadership to drive strategic IT initiatives or scale operations, I would welcome the opportunity for a brief discussion.</p>

<p>If you are not the direct hiring decision-maker for senior IT roles, please feel free to forward this email to the relevant Hiring Manager or Talent Acquisition team.</p>

<p>If you plan to discuss this opportunity, please do include your contact details in your reply so we can connect smoothly.</p>

<p>Looking forward to connecting.</p>

<br>
<p>Best regards,<br>
<strong>Sandeep Jain</strong><br>
<strong>IT Program Management Leader</strong><br>
<strong>Phone: +91-9860090620</strong><br>
<a href="mailto:sandeepjain200019@gmail.com" style="color: #0000ee;">sandeepjain200019@gmail.com</a><br>
<a href="http://www.linkedin.com/in/jain35" style="color: #0000ee;">http://www.linkedin.com/in/jain35</a><br>
<a href="https://jainsandeep729.wixsite.com/website" style="color: #0000ee;">Detailed Profile Website</a></p>
"""
    return body

def send_h1b_emails(configs, dry_run=False):
    if not configs:
        print("[Error] No active Brevo account configurations found!")
        return

    active_config = configs[0]
    sender_email = active_config['sender_email']
    sender_name = active_config['sender_name']
    account_name = active_config['name']
    api = make_brevo_api(active_config)

    candidates = get_h1b_candidates(CYCLE_LIMIT)
    if not candidates:
        print("[Status] No unsent US H1B candidate emails remaining in the database.")
        return

    if dry_run:
        print("=" * 70)
        print("=== US H1B Visa Sponsors Brevo Email Campaign Automation ===")
        print("=" * 70)
        print(f"[Subject] : {SUBJECT}")
        print(f"[Cycle Limit Target] : {CYCLE_LIMIT} emails across active Brevo accounts")
        print("-" * 70)
        for c in configs:
            print(f"  - Account: {c['name']:<25} | Sent Today: {c['sent_today']}/{c['daily_limit']} | Remaining: {c['remaining_today']}")
        print("-" * 70)
        print(f"[Active Account] Using: {account_name} ({sender_email})")
        print(f"[Status] Found {len(candidates)} unsent H1B candidates in database.")
        print("=" * 70)
        print("\n[DRY RUN MODE] Simulating sending test email...")
        test_email = "sandeepjain200019@gmail.com"
        body = build_email_body("Test H1B Sponsor Corp")
        payload = sib_api_v3_sdk.SendSmtpEmail(
            to=[{"email": test_email}],
            bcc=[{"email": MONITOR_EMAIL}],
            sender={"name": sender_name, "email": sender_email},
            subject=SUBJECT,
            html_content=body
        )
        try:
            res = api.send_transac_email(payload)
            print(f"  [OK] Sent successfully to {test_email} (BCC {MONITOR_EMAIL})! messageId: {res}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        print("[DRY RUN] Complete.\n")
        return

    available_configs = [c for c in configs if c['remaining_today'] > 0 and c['consecutive_failures'] < 3]
    if not available_configs:
        print("[Status] All Brevo accounts have reached their daily limit (290/day) or experienced errors.")
        return

    active_config = available_configs[0]
    sender_email = active_config['sender_email']
    sender_name = active_config['sender_name']
    account_name = active_config['name']
    api = make_brevo_api(active_config)

    total_cycle_capacity = sum(c['remaining_today'] for c in available_configs)
    run_limit = min(CYCLE_LIMIT, total_cycle_capacity)
    selected_targets = candidates[:run_limit]

    print("=" * 70)
    print("=== US H1B Visa Sponsors Brevo Email Campaign Automation ===")
    print("=" * 70)
    print(f"[Subject] : {SUBJECT}")
    print(f"[Cycle Limit Target] : {run_limit} emails across active Brevo accounts")
    print("-" * 70)
    
    for c in configs:
        print(f"  - Account: {c['name']:<25} | Sent Today: {c['sent_today']}/{c['daily_limit']} | Remaining: {c['remaining_today']}")
    print("-" * 70)
    print(f"[Active Account] Using: {account_name} ({sender_email})")
    print(f"[Status] Found {len(candidates)} unsent H1B candidates in database.")
    print("=" * 70)

    if dry_run:
        print("\n[DRY RUN MODE] Simulating sending test email...")
        test_email = "sandeepjain200019@gmail.com"
        body = build_email_body("Test H1B Sponsor Corp")
        payload = sib_api_v3_sdk.SendSmtpEmail(
            to=[{"email": test_email}],
            bcc=[{"email": MONITOR_EMAIL}],
            sender={"name": sender_name, "email": sender_email},
            subject=SUBJECT,
            html_content=body
        )
        try:
            res = api.send_transac_email(payload)
            print(f"  [OK] Sent successfully to {test_email} (BCC {MONITOR_EMAIL})! messageId: {res}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        print("[DRY RUN] Complete.\n")
        return

    print("\nPress ENTER to start sending US H1B emails...")
    print("Or type 'c' and press Enter to cancel...")
    try:
        user_in = input()
        if user_in.strip().lower() == 'c':
            print("Cancelled by user.")
            return
    except (EOFError, KeyboardInterrupt):
        pass

    sent_in_cycle = 0
    current_idx = 1
    bcc_sent = False

    for candidate in selected_targets:
        if active_config['remaining_today'] <= 0 or brevo_tracker.get_status(sender_email)['consecutive_failures'] >= 3:
            avail = [c for c in configs if c['remaining_today'] > 0 and brevo_tracker.get_status(c['sender_email'])['consecutive_failures'] < 3]
            if not avail:
                print("\n[Limit Reached] All available Brevo accounts reached daily limits. Stopping cycle.")
                break
            active_config = avail[0]
            sender_email = active_config['sender_email']
            sender_name = active_config['sender_name']
            account_name = active_config['name']
            api = make_brevo_api(active_config)
            print(f"\n[Account Switch] Now using Brevo account: {account_name} ({sender_email})")

        if current_idx > 1 and (current_idx - 1) % BATCH_SIZE == 0:
            break_duration = random.randint(BREAK_MIN, BREAK_MAX)
            print(f"\n[{time.strftime('%H:%M:%S')}] [Break] Sent {current_idx - 1} emails. Pausing for {break_duration}s...")
            time.sleep(break_duration)

        email = candidate['email']
        company_name = candidate['company_name']

        should_apply_bcc = not bcc_sent
        bcc_models = [sib_api_v3_sdk.SendSmtpEmailBcc(email=MONITOR_EMAIL)] if should_apply_bcc else None
        bcc_info = f" (with BCC to {MONITOR_EMAIL})" if should_apply_bcc else ""

        print(f"\n[{time.strftime('%H:%M:%S')}] [Progress: {current_idx}/{len(selected_targets)}] Sending H1B Email to {company_name} ({email}) via {account_name}{bcc_info}...")

        kwargs = {
            "to": [sib_api_v3_sdk.SendSmtpEmailTo(email=email)],
            "sender": sib_api_v3_sdk.SendSmtpEmailSender(name=sender_name, email=sender_email),
            "subject": SUBJECT,
            "html_content": build_email_body(company_name)
        }
        if bcc_models:
            kwargs["bcc"] = bcc_models

        payload = sib_api_v3_sdk.SendSmtpEmail(**kwargs)

        try:
            res = api.send_transac_email(payload)
            msg_id = getattr(res, "message_id", None) or getattr(res, "messageId", None) or str(res)
            print(f"  [OK] [{sent_in_cycle + 1}] Sent successfully to {email}{bcc_info}! messageId: {msg_id}")
            brevo_tracker.record_success(sender_email)
            record_sent_status(email, company_name, sender_email, SUBJECT, 'sent', None, str(msg_id))
            active_config['remaining_today'] -= 1
            sent_in_cycle += 1
            if should_apply_bcc:
                bcc_sent = True
        except sib_api_v3_sdk.rest.ApiException as e:
            print(f"  [X] Failed to send to {email} (API Error): {e.status} {e.reason}")
            brevo_tracker.record_failure(sender_email)
            record_sent_status(email, company_name, sender_email, SUBJECT, 'failed', str(e))
        except Exception as e:
            print(f"  [X] Error sending to {email}: {e}")
            record_sent_status(email, company_name, sender_email, SUBJECT, 'failed', str(e))

        current_idx += 1
        if current_idx <= len(selected_targets):
            delay = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)
            time.sleep(delay)

    print(f"\n[Finished] US H1B Email Cycle complete. Sent {sent_in_cycle} emails.")

def main():
    parser = argparse.ArgumentParser(description="Send US H1B Sponsors Outreach Emails via Brevo")
    parser.add_argument('--dry-run', action='store_true', help="Run dry run test email without sending to DB candidates")
    args = parser.parse_args()

    configs = load_brevo_configs()
    send_h1b_emails(configs, args.dry_run)

if __name__ == "__main__":
    main()
