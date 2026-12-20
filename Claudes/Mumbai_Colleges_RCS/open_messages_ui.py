import os
import sys
from playwright.sync_api import sync_playwright

# Determine profile directory from command line arguments, default to 'user_data_sms'
profile_folder = sys.argv[1] if len(sys.argv) > 1 else "user_data_sms"
# 2026-12-16: optional 2nd argument = browser channel ("chrome" default, "msedge" for the 2nd phone 8275472153)
CHANNEL = sys.argv[2] if len(sys.argv) > 2 else "chrome"
USER_DATA_DIR = os.path.join(os.getcwd(), os.path.expanduser(profile_folder))

def open_browser():
    if not os.path.exists(USER_DATA_DIR):
        print(f"[Info] Session folder '{USER_DATA_DIR}' not found. Creating a new session profile...")
        os.makedirs(USER_DATA_DIR, exist_ok=True)

    print(f"Launching Google Messages with your paired session profile ({profile_folder})...")
    print("Close the browser window or press Ctrl+C in this terminal when you are finished.")
    
    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                channel=CHANNEL,
                headless=False,
                args=[
                    "--start-maximized",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-blink-features=AutomationControlled"
                ],
                no_viewport=True
            )
        except Exception:
            context = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=False,
                args=[
                    "--start-maximized",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-blink-features=AutomationControlled"
                ],
                no_viewport=True
            )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://messages.google.com/web")
        
        # Wait indefinitely (or for 12 hours) until the page is closed or user interrupts
        try:
            page.wait_for_timeout(43200000)  # 12 hours
        except (KeyboardInterrupt, Exception):
            pass
        context.close()

if __name__ == "__main__":
    open_browser()
