#!/usr/bin/env python3
"""
Email Sender Script for Internship Candidates.
Sends personalized emails using Brevo Transactional Email API.
Tracks progress in SQLite and respects a daily sending limit.
"""

import os
import sys
import csv
import json
import sqlite3
import argparse
import re
import time
from datetime import datetime
import urllib.request
import urllib.error
from pathlib import Path

# Setup configuration defaults
DEFAULT_CONFIG_PATH = Path(r"/Users/sandeepjain/Downloads/Claudes/InternComm/mail_config.json")
DEFAULT_CSV_PATH = Path(r"/Users/sandeepjain/Downloads/Claudes/InternComm/Internship - PlacementHub - EdTech SaaS.csv")
DEFAULT_DB_PATH = Path(r"/Users/sandeepjain/Downloads/Claudes/InternComm/intern_emails.db")
DEFAULT_LOG_PATH = Path(r"/Users/sandeepjain/Downloads/Claudes/InternComm/email_sender.log")

EMAIL_SUBJECT = "Update on your Internship Application - PlacementHub"

def log(msg, to_file_only=False):
    """Simple logger that prints to stdout and appends to a log file."""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_line = f"[{timestamp}] {msg}"
    if not to_file_only:
        print(log_line)
    try:
        with open(DEFAULT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(log_line + "\n")
    except Exception as e:
        print(f"[{timestamp}] [WARNING] Failed to write to log file: {e}")

def init_db(db_path):
    """Initialize SQLite database and verify the schema."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sent_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT,
            name TEXT,
            mobile TEXT,
            csv_timestamp TEXT,
            sent_at TEXT,
            status TEXT,
            message_id TEXT,
            error_message TEXT
        )
    """)
    conn.commit()
    return conn

def load_brevo_config(config_path):
    """Load and validate the Brevo configuration JSON."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found at: {config_path}")
    
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    
    brevo = config.get("brevo", {})
    api_key = (os.environ.get("BREVO_API_KEY") or brevo.get("api_key") or "").strip()
    
    if not api_key or api_key.startswith("YOUR_"):
        raise ValueError(
            f"Invalid or missing Brevo API Key in config file: {config_path}\n"
            "Please configure a valid API key under 'brevo.api_key'."
        )
        
    sender = brevo.get("sender", {})
    sender_name = sender.get("name", "PlacementHub").strip()
    sender_email = sender.get("email", "").strip()
    
    if not sender_email:
        raise ValueError(f"Missing sender email in Brevo configuration: {config_path}")
        
    return {
        "api_key": api_key,
        "sender_name": sender_name,
        "sender_email": sender_email
    }

def get_sent_count_today(conn):
    """Get the number of successfully sent emails today (local time)."""
    today_date = datetime.now().strftime('%Y-%m-%d')
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM sent_emails WHERE status = 'sent' AND sent_at LIKE ?",
        (f"{today_date}%",)
    )
    return cursor.fetchone()[0]

def has_already_sent(conn, email):
    """Check if we have already successfully sent an email to this address."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT 1 FROM sent_emails WHERE email = ? AND status = 'sent'",
        (email,)
    )
    return cursor.fetchone() is not None

def record_attempt(conn, email, name, mobile, csv_timestamp, status, message_id=None, error_message=None):
    """Record an email attempt (success or failure) in the database."""
    sent_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO sent_emails (email, name, mobile, csv_timestamp, sent_at, status, message_id, error_message)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, name, mobile, csv_timestamp, sent_at, status, message_id, error_message))
    conn.commit()

def clean_first_name(full_name):
    """Format and extract the first name for personalization."""
    name_str = full_name.strip()
    if not name_str or name_str.lower() in ("na", "n/a", "-", "none"):
        return "Candidate"
    
    # Take the first token
    first_part = name_str.split()[0].strip()
    
    # Strip non-alphabetic chars from ends (e.g. if name was "Siddhi,")
    first_part = re.sub(r'^[^a-zA-Z]+|[^a-zA-Z]+$', '', first_part)
    
    if len(first_part) < 2:
        return "Candidate"
        
    return first_part.capitalize()

def validate_email(email):
    """Return True if email format appears valid, False otherwise."""
    email_pattern = r'^[^@\s]+@[^@\s]+\.[^@\s]+$'
    return bool(re.match(email_pattern, email))

def build_email_bodies(first_name):
    """Generate HTML and plain text bodies personalized with the candidate name."""
    # Plain text version
    text_content = f"""Dear {first_name},

Thank you for applying for our internship through the LinkedIn post. We have received your application.

We currently have only one or two openings for the stipend-based internship. Shortlisting for these positions is based on specific eligibility criteria, including the candidate's institute and degree.

However, we also have another opportunity that is open to all applicants—an incentive-based Software Testing Internship. Under this program, you will earn incentives based on your contributions, and upon successful completion of the internship, you will also receive an Experience Letter.

We will be sharing the detailed structure, eligibility, and incentive plan for this opportunity shortly.

Thank you for your interest, and we look forward to connecting with you again soon.

Regards,

PlacementHub"""

    # HTML version
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            color: #333333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
        }}
        p {{
            margin-bottom: 1.2em;
        }}
        .footer {{
            margin-top: 2em;
            border-top: 1px solid #e0e0e0;
            padding-top: 15px;
            color: #666666;
        }}
    </style>
</head>
<body>
    <p>Dear {first_name},</p>
    
    <p>Thank you for applying for our internship through the LinkedIn post. We have received your application.</p>
    
    <p>We currently have only one or two openings for the stipend-based internship. Shortlisting for these positions is based on specific eligibility criteria, including the candidate's institute and degree.</p>
    
    <p>However, we also have another opportunity that is open to all applicants—an incentive-based Software Testing Internship. Under this program, you will earn incentives based on your contributions, and upon successful completion of the internship, you will also receive an Experience Letter.</p>
    
    <p>We will be sharing the detailed structure, eligibility, and incentive plan for this opportunity shortly.</p>
    
    <p>Thank you for your interest, and we look forward to connecting with you again soon.</p>
    
    <div class="footer">
        <p>Regards,<br><strong>PlacementHub</strong></p>
    </div>
</body>
</html>"""

    return text_content, html_content

def send_via_brevo_api(config, recipient_email, recipient_name, html_content, text_content):
    """Send an email using Brevo SMTP/Email transactional API."""
    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "api-key": config["api_key"],
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    payload = {
        "sender": {
            "name": config["sender_name"],
            "email": config["sender_email"]
        },
        "to": [
            {
                "email": recipient_email,
                "name": recipient_name
            }
        ],
        "subject": EMAIL_SUBJECT,
        "htmlContent": html_content,
        "textContent": text_content
    }
    
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST"
    )
    
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            resp_data = json.loads(response.read().decode("utf-8"))
            # Brevo returns {"messageId": "<...>"} on success
            return resp_data.get("messageId") or "Success-No-ID"
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(error_body)
            msg = err_json.get("message") or error_body
        except Exception:
            msg = error_body
        raise RuntimeError(f"Brevo API error (HTTP {e.code}): {msg}")
    except Exception as e:
        raise RuntimeError(f"Network or request error: {e}")

def main():
    parser = argparse.ArgumentParser(description="Send personalized emails to internship candidates.")
    parser.add_argument("--config", type=str, default=str(DEFAULT_CONFIG_PATH), help="Path to mail_config.json")
    parser.add_argument("--csv", type=str, default=str(DEFAULT_CSV_PATH), help="Path to candidates CSV file")
    parser.add_argument("--db", type=str, default=str(DEFAULT_DB_PATH), help="Path to SQLite database file")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode (parse and print without sending)")
    parser.add_argument("--limit", type=int, default=200, help="Max emails to send in this run (subject to 200 daily limit)")
    parser.add_argument("--test-email", type=str, help="Send a single test email to this address and exit")
    parser.add_argument("--test-name", type=str, default="Sandeep", help="Name to use in personalized greeting for test emails")
    
    args = parser.parse_args()
    
    config_path = Path(args.config)
    csv_path = Path(args.csv)
    db_path = Path(args.db)
    
    log("=========================================")
    log("Email Sender Job Started")
    if args.dry_run:
        log("*** DRY-RUN MODE ACTIVE: No emails will be sent, no DB records created ***")
    
    # 1. Load config
    try:
        config = load_brevo_config(config_path)
        log(f"Loaded config from: {config_path}")
        log(f"Sender: {config['sender_name']} <{config['sender_email']}>")
    except Exception as e:
        log(f"FATAL: Configuration error: {e}")
        sys.exit(1)
        
    # Handle single test email option
    if args.test_email:
        test_email = args.test_email.strip().lower()
        if not validate_email(test_email):
            log(f"FATAL: Invalid test email address format: {test_email}")
            sys.exit(1)
            
        first_name = clean_first_name(args.test_name)
        text_body, html_body = build_email_bodies(first_name)
        
        if args.dry_run:
            log(f"[DRY-RUN] Would send test email to: '{test_email}'")
            log(f"Greeting: Dear {first_name},")
            log(f"Subject: {EMAIL_SUBJECT}")
            log("Email body snippet:")
            print("\n".join(text_body.split("\n")[2:7]) + "\n...")
            sys.exit(0)
            
        log(f"Sending real test email to {test_email} as 'Dear {first_name}'...")
        try:
            message_id = send_via_brevo_api(config, test_email, "Test Candidate", html_body, text_body)
            log(f"Success! Message ID: {message_id}")
            sys.exit(0)
        except Exception as err:
            log(f"Failed to send test email to {test_email}: {err}")
            sys.exit(1)

        
    # 2. Open DB
    try:
        conn = init_db(db_path)
        log(f"Database initialized at: {db_path}")
    except Exception as e:
        log(f"FATAL: Database error: {e}")
        sys.exit(1)
        
    # 3. Check Daily Limit
    sent_today = get_sent_count_today(conn)
    log(f"Emails successfully sent today (local calendar day): {sent_today}")
    
    DAILY_LIMIT = 200
    if sent_today >= DAILY_LIMIT:
        log(f"Daily limit of {DAILY_LIMIT} emails already reached today. Exiting.")
        conn.close()
        sys.exit(0)
        
    # Calculate how many we can send in this run
    remaining_daily = DAILY_LIMIT - sent_today
    run_limit = min(args.limit, remaining_daily)
    log(f"Allocated limit for this run: {run_limit} emails (Daily remaining: {remaining_daily})")
    
    # 4. Read candidates from CSV
    if not csv_path.exists():
        log(f"FATAL: CSV file not found at: {csv_path}")
        conn.close()
        sys.exit(1)
        
    candidates = []
    try:
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            # Normalize headers by stripping spaces and quotes
            reader.fieldnames = [name.strip() for name in reader.fieldnames]
            for idx, row in enumerate(reader, start=1):
                candidates.append((idx, row))
        log(f"Read {len(candidates)} records from CSV.")
    except Exception as e:
        log(f"FATAL: Error reading CSV file: {e}")
        conn.close()
        sys.exit(1)
        
    # 5. Process Candidates
    sent_count = 0
    skipped_count = 0
    failed_count = 0
    
    for idx, row in candidates:
        if sent_count >= run_limit:
            log(f"Run limit of {run_limit} emails reached. Stopping.")
            break
            
        csv_timestamp = row.get("Timestamp", "").strip()
        full_name = row.get("Name", "").strip()
        mobile = row.get("Mobile", "").strip()
        
        # Determine email: try College ID field, then fall back to Username
        email_col = "Email (if you have college id, use that)"
        email_val = row.get(email_col, "").strip()
        username_val = row.get("Username", "").strip()
        
        email = ""
        if email_val and email_val.lower() != "na" and "@" in email_val:
            email = email_val
        elif username_val and "@" in username_val:
            email = username_val
            
        email = email.strip().lower()
        
        if not email or not validate_email(email):
            log(f"Row {idx}: Skipping invalid/missing email. Found college_id: '{email_val}', username: '{username_val}'")
            continue
            
        # Check if already sent
        if not args.dry_run and has_already_sent(conn, email):
            skipped_count += 1
            log(f"Row {idx}: Skipping {email} (already sent successfully in a previous run)", to_file_only=True)
            continue
            
        first_name = clean_first_name(full_name)
        text_body, html_body = build_email_bodies(first_name)
        
        if args.dry_run:
            sent_count += 1
            print(f"\n--- [DRY-RUN] Row {idx}: Would send to '{full_name}' <{email}> ---")
            print(f"Personalized Greeting: Dear {first_name},")
            print(f"Subject: {EMAIL_SUBJECT}")
            print(f"Body snippet:\n" + "\n".join(text_body.split("\n")[2:5]) + "\n...")
            continue
            
        # Actual send
        log(f"Row {idx}: Sending email to {email} ({full_name}) as 'Dear {first_name}'...")
        try:
            # Send via API
            message_id = send_via_brevo_api(config, email, full_name, html_body, text_body)
            # Record success
            record_attempt(conn, email, full_name, mobile, csv_timestamp, "sent", message_id=message_id)
            log(f"Row {idx}: Success! Message ID: {message_id}")
            sent_count += 1
            
            # Rate limiting: Sleep 2.0 seconds after every email
            time.sleep(2.0)
            
            # Batch rate limiting: Pause 10 seconds after every 15 emails
            if sent_count > 0 and sent_count % 15 == 0:
                log(f"Sent {sent_count} emails in this run. Pausing for 10 seconds to protect sender reputation...")
                time.sleep(10.0)
            
        except Exception as err:
            failed_count += 1
            log(f"Row {idx}: Failed to send to {email}: {err}")
            # Record failure
            try:
                record_attempt(conn, email, full_name, mobile, csv_timestamp, "failed", error_message=str(err))
            except Exception as db_err:
                log(f"Row {idx}: Failed to log failure to DB: {db_err}")
                
    log("-----------------------------------------")
    log(f"Job Summary: Sent/Simulated: {sent_count}, Skipped (Already Sent): {skipped_count}, Failed: {failed_count}")
    log("Email Sender Job Completed")
    log("=========================================")
    
    conn.close()

if __name__ == "__main__":
    main()
