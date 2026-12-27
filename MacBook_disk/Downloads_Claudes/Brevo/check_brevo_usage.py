import os
import sys
import sqlite3
import json

# Ensure sys.path includes FacultyScraper for campaign helper functions
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper")
from campaign_email_sender import load_brevo_configs, make_brevo_api, sib_api_v3_sdk, get_sent_today_count, DAILY_LIMIT

def main():
    print("=" * 85)
    print("                  BREVO ACCOUNTS DAILY USAGE & QUOTA REPORT                 ")
    print("=" * 85)
    print()

    try:
        configs = load_brevo_configs()
    except Exception as e:
        print(f"[Error] Failed to load Brevo configs: {e}")
        return

    print(f"{'Account Name / Email':<42} | {'Local Sent':<10} | {'Brevo Credits':<13} | {'Status':<15}")
    print("-" * 85)

    for conf in configs:
        name = conf['name']
        email = conf['sender_email']
        display = email if email else name
        
        local_sent = get_sent_today_count(name, email)
        
        api = make_brevo_api(conf)
        account_api = sib_api_v3_sdk.AccountApi(api.api_client)
        
        try:
            acc = account_api.get_account()
            plans = getattr(acc, 'plan', [])
            rem_credits = "N/A"
            for p in plans:
                if hasattr(p, 'credits'):
                    rem_credits = f"{int(p.credits)}/300"
                    break
            
            if local_sent >= DAILY_LIMIT:
                status = "LIMIT REACHED"
            else:
                status = "ACTIVE"
        except Exception as e:
            rem_credits = "Error"
            status = "DISABLED/ERROR"

        print(f"{display:<42} | {local_sent:<4}/{DAILY_LIMIT:<4} | {rem_credits:<13} | {status:<15}")

    print("=" * 85)
    print(f"Daily Cap Per Account: {DAILY_LIMIT} emails/day | Brevo Plan Quota: 300 credits/day")
    print("=" * 85)

if __name__ == "__main__":
    main()
