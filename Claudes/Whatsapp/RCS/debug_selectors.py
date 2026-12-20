"""Debug script - dumps all button aria-labels found in Google Messages after opening a conversation."""
import os, time
from playwright.sync_api import sync_playwright

NUMBER = "9860090620"
USER_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"user_data_sms_{NUMBER}")

with sync_playwright() as p:
    try:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR, channel="chrome", headless=False,
            args=["--start-maximized","--no-first-run","--disable-blink-features=AutomationControlled"],
            no_viewport=True
        )
    except Exception:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR, headless=False,
            args=["--start-maximized","--no-first-run","--disable-blink-features=AutomationControlled"],
            no_viewport=True
        )

    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://messages.google.com/web")

    print("Waiting for conversation list...")
    page.locator("mws-conversation-list-item").first.wait_for(timeout=20000)
    time.sleep(2)

    print("Clicking first conversation...")
    page.locator("mws-conversation-list-item").first.click()
    time.sleep(2)

    # Dump ALL buttons on page
    print("\n=== ALL BUTTONS ON PAGE ===")
    buttons = page.locator("button").all()
    for i, btn in enumerate(buttons):
        try:
            label = btn.get_attribute("aria-label") or ""
            text  = btn.inner_text()[:40].replace("\n"," ").strip()
            icon  = btn.locator("mat-icon").first.inner_text().strip() if btn.locator("mat-icon").count() else ""
            print(f"  [{i:03d}] aria-label={repr(label):40s}  text={repr(text):30s}  icon={repr(icon)}")
        except Exception:
            pass

    print("\n=== LIST ITEM BUTTONS (hover first) ===")
    item = page.locator("mws-conversation-list-item").first
    item.hover()
    time.sleep(0.5)
    item_buttons = item.locator("button").all()
    for i, btn in enumerate(item_buttons):
        try:
            label = btn.get_attribute("aria-label") or ""
            icon  = btn.locator("mat-icon").first.inner_text().strip() if btn.locator("mat-icon").count() else ""
            print(f"  item btn [{i}] aria-label={repr(label)}  icon={repr(icon)}")
        except Exception:
            pass

    input("\nPress Enter to close...")
    ctx.close()
