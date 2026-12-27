import json
import time
import os
import sqlite3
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
import database

def load_configs():
    with open('mail_config.json', 'r', encoding='utf-8') as f:
        mail_config = json.load(f)
    with open('sender_config.json', 'r', encoding='utf-8') as f:
        sender_config = json.load(f)
    return mail_config, sender_config

def main():
    parser = argparse.ArgumentParser(description="Send emails for Nasscom Scraper")
    parser.add_argument('--dry-run', action='store_true', help="Do not actually send emails or update DB")
    args = parser.parse_args()

    mail_config, sender_config = load_configs()
    api_key = mail_config.get('brevo', {}).get('api_key')
    if not api_key:
        print("No Brevo API key found in mail_config.json!")
        return

    # Setup Brevo configuration
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key['api-key'] = api_key
    api_instance = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

    sender_name = sender_config.get('sender_name', 'Sandeep Jain')
    sender_email = sender_config.get('email', 'sandeep.jain@appsflow.cloud')
    campaign_name = "Internship_Inquiry_1"
    subject = sender_config.get('email_subject', 'Exploring Internship & Project Partnerships')
    template_file = sender_config.get('template_file', 'intern_email.html')

    if not os.path.exists(template_file):
        print(f"Template file {template_file} not found!")
        return
        
    with open(template_file, 'r', encoding='utf-8') as f:
        html_template = f.read()

    # Get DB connection and unsent emails
    conn = database.get_connection()
    # Batch size 10 per execution
    emails_per_run = 10
    unsent = database.get_unsent_emails(conn, campaign_name, limit=emails_per_run)

    print(f"Found {len(unsent)} emails to send.")

    sent_count = 0
    failed_count = 0

    for row in unsent:
        email_id = row['id']
        company_id = row['company_id']
        raw_r = row['email'] or ''
        unquoted_r = urllib.parse.unquote(raw_r).strip().lower()
        if any(ext in unquoted_r for ext in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '@2x', '@3x', '.resize')):
            continue
        match_r = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted_r)
        recipient_email = match_r.group(0) if match_r else row['email'].strip()
        company_name = row['company_name'] or "your company"

        print(f"[{sent_count+failed_count+1}/{len(unsent)}] Sending to {recipient_email} at {company_name}...")

        # Replace placeholders
        personalized_html = html_template.replace("{{Company Name}}", company_name)
        personalized_subject = subject.replace("{{Company Name}}", company_name)
        
        # BCC csgorama on the first email of the batch
        bcc_list = None
        if sent_count == 0:
            bcc_list = [{"email": "csgorama@gmail.com"}]

        send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
            to=[{"email": recipient_email}],
            bcc=bcc_list,
            sender={"name": sender_name, "email": sender_email},
            subject=personalized_subject,
            html_content=personalized_html,
            reply_to={"email": sender_config.get('forward_to', sender_email), "name": sender_name}
        )

        if args.dry_run:
            print(f"[DRY-RUN] Sending test email to csgorama@gmail.com instead of {recipient_email}")
            
            # Modify the email object for the test send
            send_smtp_email.to = [{"email": "csgorama@gmail.com"}]
            send_smtp_email.bcc = None # Remove BCC since it's going directly to the test inbox
            
            try:
                api_instance.send_transac_email(send_smtp_email)
                print("[DRY-RUN] Test email successfully sent to csgorama@gmail.com!")
            except ApiException as e:
                print(f"[DRY-RUN] Failed to send test email: {e}")
                
            print("[DRY-RUN] Exiting after 1 test email. Database was not updated.")
            break

        try:
            api_instance.send_transac_email(send_smtp_email)
            database.log_email_delivery(conn, company_id, recipient_email, campaign_name, 'sent')
            sent_count += 1
            time.sleep(2) # Slight delay to avoid rate limits
        except ApiException as e:
            print(f"Failed to send to {recipient_email}: {e}")
            database.log_email_delivery(conn, company_id, recipient_email, campaign_name, 'failed', str(e))
            failed_count += 1

    print(f"\nDone! Sent: {sent_count}, Failed: {failed_count}")

if __name__ == '__main__':
    main()
