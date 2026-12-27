#!/usr/bin/env python3
# linkedin_connect.py

import os
import sys
import re
import time
import random
import sqlite3
import logging
import subprocess

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.firefox import GeckoDriverManager

# ==================== CONSTANTS & SETUP ====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "linkedin_connect.log")
DB_FILE = os.path.join(BASE_DIR, "tpo_results.db")
MARIONETTE_PORT = 2828  # Marionette port

# Set up logging
logger = logging.getLogger("LinkedIn_Connect")
logger.setLevel(logging.INFO)

# File handler
fh = logging.FileHandler(LOG_FILE, encoding='utf-8')
fh.setLevel(logging.INFO)
fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(fh)

# Console handler
ch = logging.StreamHandler(sys.stdout)
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
logger.addHandler(ch)

# ==================== DATABASE OPERATION ====================
def init_db_column(conn):
    """Ensure results table has the linkedin_invite_status column."""
    cursor = conn.cursor()
    
    # Check if column exists
    cursor.execute("PRAGMA table_info(results)")
    columns = [col[1] for col in cursor.fetchall()]
    
    if "linkedin_invite_status" not in columns:
        logger.info("🔧 Database migration: Adding column 'linkedin_invite_status' to results table...")
        try:
            cursor.execute("ALTER TABLE results ADD COLUMN linkedin_invite_status TEXT DEFAULT 'pending'")
            conn.commit()
            logger.info("✅ Column added successfully.")
        except Exception as e:
            logger.error(f"❌ Migration failed: {e}")
            sys.exit(1)

def get_next_pending_email(conn):
    """Gets the first record with pending status."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, email, name 
        FROM results 
        WHERE email IS NOT NULL AND email != '' 
          AND (linkedin_invite_status IS NULL OR linkedin_invite_status = 'pending')
        ORDER BY id 
        LIMIT 1
    """)
    return cursor.fetchone()

def update_invite_status(conn, record_id, status):
    """Updates status for a specific record."""
    cursor = conn.cursor()
    cursor.execute("UPDATE results SET linkedin_invite_status = ? WHERE id = ?", (status, record_id))
    conn.commit()

# ==================== BROWSER LAUNCHER ====================
def detect_marionette_port():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", MARIONETTE_PORT))
        s.close()
        return True
    except Exception:
        return False

def get_firefox_driver():
    logger.info("🔌 Connecting to Firefox webdriver...")
    marionette_ready = detect_marionette_port()

    ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
    if not os.path.exists(ff_exe):
        ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"

    if not marionette_ready:
        if os.path.exists(ff_exe):
            logger.info("🚀 Launching Firefox with --marionette...")
            subprocess.Popen([ff_exe, "--marionette"])
            logger.info("⏳ Waiting 15 seconds for Firefox to load...")
            time.sleep(15)
        else:
            logger.warning(f"⚠️ Firefox not found at '{ff_exe}'. Scraping may fail if not already running on port {MARIONETTE_PORT}.")

    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"⚠️ GeckoDriverManager failed: {e}. Resolving from cache...")
        wdm_path = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), ".wdm")
        import glob
        candidates = []
        if os.path.exists(wdm_path):
            candidates = sorted(
                glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe"), recursive=True),
                key=os.path.getmtime,
                reverse=True
            )
        gecko = candidates[0] if candidates else "geckodriver"

    options = Options()
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    
    service = Service(gecko, service_args=['--marionette-port', str(MARIONETTE_PORT), '--connect-existing'])
    
    try:
        driver = webdriver.Firefox(service=service, options=options)
        driver.set_page_load_timeout(35)
        logger.info("✅ Connected to Firefox successfully via Marionette!")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to connect to Firefox: {e}")
        return None

# ==================== LINKEDIN INVITER ====================
def send_linkedin_invite_by_email(driver, email, name=""):
    """Navigates to LinkedIn People search using institution name, extracts profile URL, opens the profile and connects.
    Uses the exact same proven JS selectors as Zlinkedin_tasks.py."""
    import urllib.parse

    # Build a smart search query: use institution name + email domain for accuracy
    email_domain = email.split("@")[-1] if "@" in email else email
    if name:
        # Strip pipe-separated suffixes like '| IIT BHU' and clean up
        clean_name = name.split("|")[0].strip()
        search_query = f"{clean_name} {email_domain}"
    else:
        search_query = email_domain

    encoded_query = urllib.parse.quote(search_query)
    # Use LinkedIn People filter for precise results
    search_url = f"https://www.linkedin.com/search/results/people/?keywords={encoded_query}"
    logger.info(f"🔎 Searching LinkedIn People for '{search_query}': {search_url}")

    try:
        driver.get(search_url)
    except Exception as e:
        logger.error(f"❌ Navigation failed: {e}")
        return "failed"

    time.sleep(random.uniform(4.0, 6.0))

    # Check login status
    cur_url = driver.current_url.lower()
    if any(x in cur_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in to LinkedIn. Please log in first in your Firefox window!")
        return "not_logged_in"

    # Find search result card and extract profile /in/ URL
    card_selectors = [
        "li.reusable-search__result-container",
        ".reusable-search__result-container",
        "div[role='listitem']",
        "[role='listitem']",
        "li.entity-result",
        ".entity-result"
    ]

    card = None
    for sel in card_selectors:
        found_els = driver.find_elements(By.CSS_SELECTOR, sel)
        if found_els:
            card = found_els[0]
            break

    if not card:
        logger.info(f"ℹ️ No search result card found for: '{search_query}'")
        return "no_profile"

    profile_url = None
    try:
        for anchor in card.find_elements(By.TAG_NAME, "a"):
            href = anchor.get_attribute("href") or ""
            if "/in/" in href:
                profile_url = href.split("?")[0]
                break
    except Exception as e:
        logger.warning(f"⚠️ Error parsing profile URL: {e}")

    if not profile_url:
        logger.info(f"ℹ️ No /in/ profile link found in search result for: '{search_query}'")
        return "no_profile"

    # Navigate directly to profile page
    logger.info(f"🔗 Found profile URL: {profile_url}. Navigating to profile...")
    try:
        driver.get(profile_url)
        time.sleep(random.uniform(5.0, 7.0))
    except Exception as e:
        logger.error(f"❌ Navigation to profile page failed: {e}")
        return "failed"

    cur_url = driver.current_url.lower()
    if any(x in cur_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Redirected to login page. Not logged in!")
        return "not_logged_in"

    # Wait for profile buttons to load before searching
    logger.info("⏳ Waiting for profile page buttons to load...")
    try:
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, "//button[@aria-label] | //button[contains(text(),'Connect') or contains(text(),'Message') or contains(text(),'Follow')]"))
        )
        logger.info("✅ Profile buttons detected. Proceeding...")
    except Exception:
        logger.warning("⚠️ Timed out waiting for buttons. Proceeding anyway...")
        time.sleep(3.0)

    # ---- MANUAL CONFIRMATION: Show profile and ask user to confirm ----
    print("\n" + "="*60)
    print(f"  🔎 Profile found for email: {email}")
    print(f"  🌐 URL: {profile_url}")
    print("="*60)
    print("  👀 Please CHECK the Firefox window — is this the correct TPO?")
    print("  ⏳ You have 30 seconds to review the profile...")
    print("="*60)
    for remaining in range(30, 0, -1):
        print(f"  ⏱  {remaining} seconds remaining...", end="\r")
        time.sleep(1)
    print()
    print()
    print("  Press  Y  to SEND invite")
    print("  Press  N  to SKIP this profile")
    print("="*60)
    user_choice = ""
    while user_choice not in ["y", "n"]:
        user_choice = input("  Your choice (Y/N): ").strip().lower()
    print("="*60 + "\n")

    if user_choice == "n":
        logger.info("⏭️ User chose to SKIP this profile.")
        return "no_profile"

    # ---- STEP 1: Try direct Connect button (exact JS from Zlinkedin_tasks.py) ----
    logger.info("🔍 Checking for primary Connect button...")
    connect_clicked = False
    primary_connect_btn = None
    try:
        primary_connect_btn = driver.execute_script("""
            const btns = Array.from(document.querySelectorAll('button'));
            return btns.find(b => {
                const txt = (b.textContent || '').trim().toLowerCase();
                return txt === 'connect' && b.offsetHeight > 0;
            }) || null;
        """)
        if primary_connect_btn:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", primary_connect_btn)
            time.sleep(random.uniform(0.5, 1.0))
            driver.execute_script("arguments[0].click();", primary_connect_btn)
            logger.info("✅ Clicked primary Connect button directly.")
            connect_clicked = True
            time.sleep(random.uniform(2.0, 3.5))
    except Exception as e:
        logger.debug(f"Error checking primary connect: {e}")

    # ---- STEP 2: Triple dot (More) → Connect (exact JS from Zlinkedin_tasks.py) ----
    if not connect_clicked:
        logger.info("ℹ️ No primary Connect button. Clicking triple dot (More) button...")
        try:
            more_btn = driver.execute_script("""
                const btns = Array.from(document.querySelectorAll('button'));
                return btns.find(b => {
                    const label = (b.getAttribute('aria-label') || '').toLowerCase();
                    const txt = (b.textContent || '').trim().toLowerCase();
                    return label.includes('more actions') || label.includes('more options') || txt === 'more';
                }) || null;
            """)
            if more_btn:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", more_btn)
                time.sleep(random.uniform(0.5, 1.0))
                driver.execute_script("arguments[0].click();", more_btn)
                logger.info("👉 Clicked More (triple dot) dropdown button.")
                time.sleep(random.uniform(1.5, 2.5))

                # Find Connect inside dropdown (exact JS from Zlinkedin_tasks.py)
                connect_item = driver.execute_script("""
                    const items = Array.from(document.querySelectorAll('.artdeco-dropdown__item, [role="button"], button, span, a'));
                    return items.find(i => {
                        const txt = (i.textContent || '').trim().toLowerCase();
                        return txt === 'connect' || (txt.includes('connect') && !txt.includes('connection'));
                    }) || null;
                """)
                if connect_item:
                    driver.execute_script("arguments[0].click();", connect_item)
                    logger.info("✅ Clicked Connect from More dropdown.")
                    connect_clicked = True
                    time.sleep(random.uniform(2.0, 3.5))
                else:
                    logger.warning("⚠️ Connect option not found in dropdown.")
            else:
                logger.warning("⚠️ More (triple dot) dropdown button not found on profile.")
        except Exception as dropdown_err:
            logger.warning(f"⚠️ Error navigating dropdown: {dropdown_err}")

    if not connect_clicked:
        # Check if already connected or pending
        try:
            for btn in driver.find_elements(By.XPATH, "//button"):
                txt = (btn.get_attribute("textContent") or btn.text or "").strip().lower()
                if "pending" in txt or "withdraw" in txt:
                    logger.info("ℹ️ Connection already pending for this profile.")
                    return "already_sent"
                if "message" in txt:
                    logger.info("ℹ️ Already connected to this member.")
                    return "already_connected"
        except Exception:
            pass
        logger.info("ℹ️ Unable to click Connect on this profile.")
        return "no_connect_button"

    # ---- STEP 3: Handle "Send without a note" popup (exact logic from Zlinkedin_tasks.py) ----
    outlet = None
    try:
        outlet = driver.find_element(By.ID, "interop-outlet")
    except Exception:
        pass

    modal_appeared = False
    try:
        if outlet:
            modal_appeared = driver.execute_script(
                "var r=arguments[0].shadowRoot; return r ? r.querySelectorAll('button, textarea').length > 0 : false;",
                outlet
            )
        if not modal_appeared:
            modal_appeared = bool(driver.find_elements(By.XPATH,
                "//div[@role='dialog'] | //div[contains(@class,'modal')] | //textarea"))
    except Exception:
        pass

    if not modal_appeared:
        # No popup — check if sent directly
        btn_text_after = ""
        if primary_connect_btn:
            try:
                btn_text_after = (primary_connect_btn.get_attribute("textContent") or primary_connect_btn.text or "").strip().lower()
            except Exception:
                pass
        if "pending" in btn_text_after or "sent" in btn_text_after or "withdraw" in btn_text_after or not primary_connect_btn:
            logger.info("✅ Connection sent directly (no popup)!")
            return "sent"
        else:
            logger.warning(f"⚠️ No popup appeared and button state is: '{btn_text_after}'.")
            return "failed"

    # Popup appeared — find and click "Send without a note"
    send_without_btn = None
    if outlet:
        send_without_btn = driver.execute_script("""
            var parent = arguments[0];
            var root = parent ? parent.shadowRoot : null;
            if (!root) return null;
            var els = root.querySelectorAll('button');
            for (var i = 0; i < els.length; i++) {
                var txt = (els[i].textContent || '').trim().toLowerCase();
                if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
            }
            return null;
        """, outlet)

    if not send_without_btn:
        for elem in driver.find_elements(By.XPATH, "//button | //a"):
            try:
                txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                if "without" in txt and ("send" in txt or "connect" in txt):
                    send_without_btn = elem; break
            except Exception:
                pass

    if not send_without_btn:
        # Only look inside a dialog/modal to avoid clicking unrelated page buttons
        for elem in driver.find_elements(By.XPATH, "//div[@role='dialog']//button | //div[contains(@class,'modal')]//button"):
            try:
                txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                if txt in ["send invitation", "send without a note"]:
                    send_without_btn = elem; break
            except Exception:
                pass

    if send_without_btn:
        logger.info(f"👉 Clicking 'Send without a note' button (text: '{(send_without_btn.get_attribute('textContent') or send_without_btn.text or '').strip()}')...")
        try:
            send_without_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", send_without_btn)
        time.sleep(random.uniform(2.5, 4.0))

        # --- Primary verification: did profile button change to Pending/Withdraw? ---
        invite_confirmed = False
        try:
            all_btns = driver.find_elements(By.XPATH, "//button")
            for btn in all_btns:
                btn_txt = (btn.get_attribute("textContent") or btn.text or "").strip().lower()
                if "pending" in btn_txt or "withdraw" in btn_txt:
                    logger.info(f"✅ Invite confirmed! Profile button now shows: '{btn_txt}'")
                    invite_confirmed = True
                    break
        except Exception:
            pass

        # --- Fallback verification: popup closed? ---
        if not invite_confirmed:
            popup_closed = False
            try:
                if outlet:
                    popup_closed = not driver.execute_script("""
                        var r = arguments[0].shadowRoot;
                        if (!r) return false;
                        var els = r.querySelectorAll('button');
                        for (var i = 0; i < els.length; i++) {
                            var txt = (els[i].textContent || '').toLowerCase();
                            if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                return true;
                            }
                        }
                        return false;
                    """, outlet)
                else:
                    popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
            except Exception:
                popup_closed = True

            if popup_closed:
                # Check for error/limit messages on page
                limit_hit = False
                try:
                    page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
                    if any(x in page_text for x in ["invitation limit", "weekly limit", "too many", "reached your limit"]):
                        logger.warning("⚠️ LinkedIn invite limit reached! Popup closed due to limit, NOT because invite was sent.")
                        limit_hit = True
                except Exception:
                    pass
                if not limit_hit:
                    logger.info("✅ Popup closed. Connection invite likely sent.")
                    invite_confirmed = True
            else:
                logger.warning("⚠️ Popup did not close — invite may have hit a limit.")
                try:
                    driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                except Exception:
                    pass

        if invite_confirmed:
            return "sent"
        else:
            return "failed"
    else:
        logger.warning("⚠️ 'Send without a note' button not found in modal.")
        try:
            driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
        except Exception:
            pass
        return "failed"


def play_sent_beep_alarm():
    """Sounds a triple beep success alarm."""
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1000, 200)
            time.sleep(0.1)
    except Exception:
        print("\a\a\a", end="", flush=True)


# ==================== MAIN PIPELINE ====================
def main():
    logger.info("============================================================")
    logger.info("   LinkedIn Connection Inviter (Single Record Run)")
    logger.info("============================================================")

    conn = sqlite3.connect(DB_FILE)
    init_db_column(conn)

    # Launch driver once — reuse across records
    driver = get_firefox_driver()
    if not driver:
        logger.critical("❌ Cannot proceed without a Firefox webdriver instance. Exiting.")
        conn.close()
        sys.exit(1)


    try:
        while True:
            # Fetch next pending record
            record = get_next_pending_email(conn)
            if not record:
                logger.info("🎉 No more pending records in database!")
                break

            record_id, email_field, name = record
            logger.info(f"📋 Selected Record ID {record_id} | Name: '{name}'")
            logger.info(f"📧 Emails Field Content: '{email_field}'")

            # Split comma-separated emails
            emails = [e.strip() for e in email_field.split(",") if e.strip()]
            if not emails:
                logger.warning("⚠️ No valid email address found. Skipping record.")
                update_invite_status(conn, record_id, "failed")
                continue

            final_status = "no_profile"
            for idx, email in enumerate(emails):
                logger.info(f"🚀 Processing email {idx+1}/{len(emails)}: '{email}'")
                status = send_linkedin_invite_by_email(driver, email, name)

                if status == "not_logged_in":
                    logger.error("🛑 Stopping process. Please log in to LinkedIn first!")
                    sys.exit(1)

                if status in ["sent", "already_sent", "already_connected"]:
                    final_status = status
                    break

                if status == "no_connect_button":
                    final_status = "no_connect_button"

                if status == "failed":
                    final_status = "failed"

                # Delay before next email in same record
                if idx < len(emails) - 1:
                    time.sleep(random.uniform(3.0, 5.0))

            # Save status for this record
            update_invite_status(conn, record_id, final_status)
            logger.info(f"💾 Record ID {record_id} status updated to: '{final_status}'")

            if final_status in ["sent", "already_sent", "already_connected"]:
                # Stop after successfully sending (or confirming) an invite
                if final_status == "sent":
                    play_sent_beep_alarm()
                    logger.info("⏳ Invitation sent! Pausing 30 seconds so you can check the screen...")
                    time.sleep(30)
                break

            if final_status == "no_profile":
                logger.info("⏭️ No LinkedIn profile found for this record. Moving to next...")
                time.sleep(random.uniform(2.0, 3.0))
                continue

            # For failed / no_connect_button — also move to next
            logger.info(f"⏭️ Status '{final_status}' — moving to next record...")
            time.sleep(random.uniform(2.0, 3.0))

    except KeyboardInterrupt:
        logger.warning("⚠️ Execution interrupted by user.")
    finally:
        try:
            driver.quit()
            logger.info("✓ Browser session closed.")
        except Exception:
            pass
        conn.close()

if __name__ == "__main__":
    main()
