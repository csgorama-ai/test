import os
import sys
import time
import subprocess
from playwright.sync_api import sync_playwright

NUMBER = "8275472153"
PROFILE_FOLDER = "user_data_sms_8275472153"
RCS_DIR = os.path.dirname(os.path.abspath(__file__))
USER_DATA_DIR = os.path.join(RCS_DIR, PROFILE_FOLDER)

def speak(text):
    """Uses Windows PowerShell Text-to-Speech to make voice announcements."""
    print(f"[Voice] {text}")
    escaped_text = text.replace("'", "''")
    ps_command = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{escaped_text}')"
    try:
        subprocess.Popen(["powershell", "-Command", ps_command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[Voice Error] {e}")

def launch_browser(p):
    """Launch Chrome with persistent profile, fallback to Chromium."""
    try:
        return p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            channel="chrome",
            headless=False,
            args=["--start-maximized", "--no-first-run", "--no-default-browser-check",
                  "--disable-blink-features=AutomationControlled"],
            no_viewport=True
        )
    except Exception:
        print("[Browser] Chrome not found, falling back to Chromium...")
        return p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            args=["--start-maximized", "--no-first-run", "--no-default-browser-check",
                  "--disable-blink-features=AutomationControlled"],
            no_viewport=True
        )

def wait_for_pairing(page):
    """Wait for device pairing — same interactive pattern as rcs_sender_iic.py."""
    print("[Google Messages] Checking pairing status...")
    logged_in = False
    try:
        page.locator("mws-conversation-list-item").first.wait_for(timeout=10000)
        logged_in = True
        print("[✓] Already paired — conversation list detected.")
    except Exception:
        print("[!] Conversation list not visible yet.")

    if not logged_in:
        speak("Google Messages opened. Please scan the QR code to pair your device.")
        while True:
            print("\n" + "=" * 65)
            print(f"  ACTION REQUIRED: Open Google Messages on {NUMBER}")
            print("  Tap top menu -> Device pairing -> Scan QR code shown")
            print("=" * 65)
            ans = input("Is pairing complete? (y = yes / r = retry / c = cancel): ").strip().lower()
            if ans == "y":
                try:
                    page.locator("mws-conversation-list-item").first.wait_for(timeout=5000)
                    print("[✓] Conversation list confirmed.")
                    break
                except Exception:
                    anyway = input("[Warn] List not visible. Proceed anyway? (y/n): ").strip().lower()
                    if anyway == "y":
                        break
            elif ans == "c":
                print("[Exit] Cancelled.")
                return False
            else:
                try:
                    page.locator("mws-conversation-list-item").first.wait_for(timeout=5000)
                    print("[✓] Conversation list now visible!")
                    break
                except Exception:
                    print("[!] Still not paired.")
    else:
        input("\n[✓] Paired! Press Enter to start deleting messages... ")

    return True

def delete_top_conversation(page, index):
    """
    Hover the first conversation item → click 'Options for <name>' button
    → click Delete → confirm.

    Proven selectors from debug_selectors.py inspection:
      - List item options button: aria-label starts with 'Options for'
      - Conversation menu (in header): aria-label='Conversation menu'
      - Delete menu item: text contains 'Delete'
      - Confirm button: text 'Delete' inside dialog
    """
    try:
        # Grab the first list item
        first = page.locator("mws-conversation-list-item").first
        first.wait_for(timeout=8000)

        # ── Approach 1: Hover list item → click its "Options for …" button ──
        first.hover()
        time.sleep(0.5)

        options_btn = first.locator("button[aria-label^='Options for']").first
        try:
            options_btn.wait_for(timeout=2000)
            options_btn.click()
        except Exception:
            # ── Approach 2: Open conversation → click 'Conversation menu' header button ──
            first.click()
            time.sleep(1.5)
            conv_menu = page.locator("button[aria-label='Conversation menu']").first
            conv_menu.wait_for(timeout=4000)
            conv_menu.click()

        time.sleep(0.8)

        # ── Click Delete / Move to trash in dropdown ──
        # Google Messages uses "Move to trash" not "Delete" in the list item context menu
        delete_btn = page.locator(
            "button:has-text('Move to trash'), "
            "[role='menuitem']:has-text('Move to trash'), "
            "button:has-text('Trash'), "
            "[role='menuitem']:has-text('Trash'), "
            "button:has-text('Delete'), "
            "[role='menuitem']:has-text('Delete')"
        ).first
        delete_btn.wait_for(timeout=4000)
        delete_btn.click()
        time.sleep(0.8)

        # ── Confirm in dialog ──
        confirm_btn = page.locator(
            "[role='dialog'] button:has-text('Move to trash'), "
            "[role='dialog'] button:has-text('Trash'), "
            "[role='dialog'] button:has-text('Delete'), "
            "[role='dialog'] button:has-text('OK')"
        ).first
        try:
            confirm_btn.wait_for(timeout=3000)
        except Exception:
            # Fallback: any button in dialog
            confirm_btn = page.locator("[role='dialog'] button").first
            confirm_btn.wait_for(timeout=2000)

        confirm_btn.click()
        time.sleep(1.2)
        return True

    except Exception as ex:
        print(f"  [Error #{index}] {ex}")
        # Escape any open menus/dialogs before retrying
        try:
            page.keyboard.press("Escape")
            time.sleep(0.5)
        except Exception:
            pass
        return False

def main():
    os.makedirs(USER_DATA_DIR, exist_ok=True)

    print("=" * 65)
    print("  Google Messages — Delete All Conversations One By One")
    print(f"  Number        : {NUMBER}")
    print(f"  Profile Folder: {USER_DATA_DIR}")
    print("=" * 65)

    speak(f"Starting Google Messages delete script for number {NUMBER}")

    with sync_playwright() as p:
        context = launch_browser(p)
        page = context.pages[0] if context.pages else context.new_page()

        print("\n[Step 1] Loading Google Messages Web...")
        page.goto("https://messages.google.com/web")

        # Step 2: Pairing check (same interactive pattern as rcs_sender_iic.py)
        paired = wait_for_pairing(page)
        if not paired:
            context.close()
            return

        print("\n[Step 3] Letting conversation list stabilise...")
        time.sleep(3)

        speak("Starting deletion of messages one by one.")
        deleted_count = 0
        consecutive_failures = 0
        empty_checks = 0           # How many times in a row we've seen 0 conversations
        MAX_FAILURES  = 5          # Stop if 5 delete-attempts in a row fail
        MAX_EMPTY_CHECKS = 3       # Confirm done only after 3 consecutive empty checks

        print("[Step 4] Deleting conversations one by one...\n")
        while True:
            count = page.locator("mws-conversation-list-item").count()

            if count == 0:
                empty_checks += 1
                print(f"\n  [Check {empty_checks}/{MAX_EMPTY_CHECKS}] No conversations visible.")

                if empty_checks >= MAX_EMPTY_CHECKS:
                    print("\n" + "=" * 65)
                    print(f"  [✓] DONE! All conversations deleted. Total: {deleted_count}")
                    print("=" * 65)
                    speak(f"All messages deleted. Total {deleted_count}.")
                    break

                # ── Full page reload (same as manual browser refresh) ──
                print("  [Reload] Navigating to Google Messages to reload conversation list...")
                try:
                    page.goto("https://messages.google.com/web")
                    # Wait up to 30s for conversations to appear after reload
                    page.locator("mws-conversation-list-item").first.wait_for(timeout=30000)
                    new_count = page.locator("mws-conversation-list-item").count()
                    print(f"  [✓] Reloaded — {new_count} conversation(s) now visible. Resuming deletion...")
                    empty_checks = 0   # Reset — conversations loaded, keep deleting
                except Exception:
                    print(f"  [Info] No conversations after reload (check {empty_checks}/{MAX_EMPTY_CHECKS}).")
                continue  # Recount after reload

            # Conversations exist — reset empty counter and delete top one
            empty_checks = 0
            success = delete_top_conversation(page, deleted_count + 1)

            if success:
                deleted_count += 1
                consecutive_failures = 0
                print(f"  [✓] Deleted #{deleted_count}  (remaining approx: {max(0, count - 1)})")
            else:
                consecutive_failures += 1
                print(f"  [!] Failed attempt #{consecutive_failures} of {MAX_FAILURES}")
                if consecutive_failures >= MAX_FAILURES:
                    print(f"\n[Stop] {MAX_FAILURES} consecutive failures. Stopping.")
                    speak("Stopping. Too many failures.")
                    break
                time.sleep(1)

        print("\nDone. Closing browser...")
        time.sleep(2)
        context.close()

if __name__ == "__main__":
    main()
