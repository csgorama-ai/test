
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

# Database & Config Paths
NL_DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db"
BREVO_ACCOUNTS_DIR = r"/Users/sandeepjain/Downloads/Claudes/Brevo/Brevo"

SUBJECT = "IT Program Management Leader – Exploring International Scaling Opportunities (GCC)"
DAILY_LIMIT = 290
CYCLE_LIMIT = 580
MONITOR_EMAIL = "csgorama@gmail.com"

RANDOM_DELAY_MIN = 2
RANDOM_DELAY_MAX = 5
BATCH_SIZE = 15
BREAK_MIN = 30
BREAK_MAX = 60

ASSET_EXTENSIONS = (
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.bmp', '.ico', '.tiff', '.tif',
    '.css', '.js', '.woff', '.woff2', '.ttf', '.eot', '.pdf', '.zip', '.mp4', '.mp3',
    '@2x', '@3x', '@1x', '.resize'
)

# Only exclude system noise and spam traps
STRICT_EXCLUDE_KEYWORDS = (
    'postmaster', 'hostmaster', 'webmaster', 'abuse', 'noc', 'root', 'security',
    'sentry', 'noreply', 'no-reply', 'donotreply', 'wordpress', 'example'
)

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

def clean_email(raw_email):
    if not raw_email:
        return ""
    unquoted = urllib.parse.unquote(raw_email).strip().lower()
    
    if ".." in unquoted or "sentry" in unquoted or "ingest" in unquoted:
        return ""

    for ext in ASSET_EXTENSIONS:
        if ext in unquoted:
            return ""

    match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted)
    if not match:
        return ""
        
    email = match.group(0)
    if ".." in email:
        return ""
        
    local_part = email.split('@')[0]
    
    for kw in STRICT_EXCLUDE_KEYWORDS:
        if local_part == kw or local_part.startswith(kw + '.') or local_part.startswith(kw + '_'):
            return ""

    if len(email) > 80 or len(local_part) > 60:
        return ""
        
    return email

def get_netherlands_candidates(run_limit):
    conn = sqlite3.connect(NL_DB_PATH)
    conn.row_factory = sqlite3.Row
    init_tracking_db(conn)
    cursor = conn.cursor()

    already_sent = set()
    for row in cursor.execute("SELECT LOWER(TRIM(email)) FROM email_sent WHERE email IS NOT NULL AND TRIM(email) != ''"):
        already_sent.add(row[0])
    already_sent |= refresh_and_load_exclude_always()

    candidates = []
    seen = set()

    for r in cursor.execute("SELECT email, company_name FROM netherlands_sponsors WHERE email IS NOT NULL AND email != ''"):
        raw = r['email']
        # Handle multiple emails separated by commas
        for single in raw.split(','):
            e = clean_email(single)
            if e and e not in already_sent and e not in seen and not is_company_blocked(e):
                seen.add(e)
                candidates.append({'email': e, 'company_name': r['company_name'] or 'Your Company'})
                if len(candidates) >= run_limit * 2:
                    break
        if len(candidates) >= run_limit * 2:
            break

    conn.close()
    return candidates

def record_sent_status(email, company_name, from_profile, subject, status, error_message=None, message_id=None):
    conn = sqlite3.connect(NL_DB_PATH)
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

<p>I am keen to explore how my strategic execution capabilities and proven leadership can support your growth objectives.</p>

<p>Best regards,<br>
<strong>Sandeep Jain</strong><br>
Senior IT Program Management Leader<br>
Email: csgorama@gmail.com</p>"""
    return body

def main():
    parser = argparse.ArgumentParser(description="Send Netherlands IND Sponsors Outreach Emails via Brevo")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode - don't actually send emails")
    args = parser.parse_args()

    print("=========================================================")
    print("   NETHERLANDS IND RECOGNISED SPONSORS BREVO SENDER     ")
    print("=========================================================")
    
    configs = load_brevo_configs()
    if not configs:
        print("[Error] No valid Brevo accounts configured in /Users/sandeepjain/Downloads/Claudes/Brevo//Brevo!")
        return

    active_configs = [c for c in configs if c['remaining_today'] > 0 and c['consecutive_failures'] < 3]
    total_quota = sum(c['remaining_today'] for c in active_configs)
    
    print(f"[Config] Found {len(configs)} total Brevo account(s). {len(active_configs)} active with {total_quota} total quota today.")

    if total_quota <= 0:
        print("[Status] Daily quota reached across all Brevo accounts!")
        return

    candidates = get_netherlands_candidates(total_quota)
    print(f"[Candidates] Loaded {len(candidates)} unsent candidate email(s) from Netherlands database.")

    if not candidates:
        print("[Status] No unsent Netherlands Sponsor candidate emails remaining in the database.")
        return

    sent_count = 0
    cand_idx = 0

    for conf in active_configs:
        api_instance = make_brevo_api(conf)
        rem = conf['remaining_today']
        print(f"\n--- Processing with Account: {conf['name']} ({conf['sender_email']}) | Quota: {rem} ---")

        while rem > 0 and cand_idx < len(candidates):
            cand = candidates[cand_idx]
            cand_idx += 1

            send_email = cand['email']
            comp_name = cand['company_name']

            body = build_email_body(comp_name)
            send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
                to=[{"email": send_email}],
                sender={"name": conf['sender_name'], "email": conf['sender_email']},
                subject=SUBJECT,
                html_content=body
            )

            if args.dry_run:
                print(f"  [DRY RUN] Would send to: {send_email} ({comp_name}) from {conf['sender_email']}")
                sent_count += 1
                rem -= 1
                continue

            try:
                resp = api_instance.send_transac_email(send_smtp_email)
                msg_id = getattr(resp, 'message_id', str(resp))
                print(f"  [SUCCESS] [{sent_count + 1}] Sent to: {send_email} ({comp_name}) | Message ID: {msg_id}")
                record_sent_status(send_email, comp_name, conf['sender_email'], SUBJECT, "SENT", message_id=msg_id)
                brevo_tracker.record_success(conf['sender_email'])
                sent_count += 1
                rem -= 1
                time.sleep(random.uniform(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX))
            except ApiException as e:
                print(f"  [FAILED] {send_email}: {e}")
                record_sent_status(send_email, comp_name, conf['sender_email'], SUBJECT, "FAILED", error_message=str(e))
                brevo_tracker.record_failure(conf['sender_email'], str(e))
                break
            except Exception as ex:
                print(f"  [ERROR] {send_email}: {ex}")
                record_sent_status(send_email, comp_name, conf['sender_email'], SUBJECT, "ERROR", error_message=str(ex))
                break

    print("\n=========================================================")
    print(f" Campaign finished! Total emails sent in this run: {sent_count}")
    print("=========================================================")

if __name__ == '__main__':
    main()
