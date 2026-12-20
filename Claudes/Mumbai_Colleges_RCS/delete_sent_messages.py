# delete_sent_messages.py
# Ad-hoc Google Messages cleanup for 7249072620 (Mumbai_Colleges_RCS profile).
# Deletes every conversation one-by-one until the list is empty — no delete cap.
# Not part of Run_Daily_Suites; run manually via Launchers\...\Delete_Sent_Messages_RCS.bat
from __future__ import annotations

import json
import os
import subprocess
import time

from playwright.sync_api import sync_playwright

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "sms_config.json")
NUMBER = "7249072620"
DEFAULT_PROFILE = r"E:\Claudes\Whatsapp\RCS\user_data_sms"


def load_profile_dir() -> str:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
        for sender in cfg.get("senders") or []:
            if str(sender.get("number") or "").strip() == NUMBER:
                folder = (sender.get("profile_folder") or "").strip()
                if folder:
                    return folder if os.path.isabs(folder) else os.path.join(SCRIPT_DIR, folder)
    except Exception as e:
        print(f"[Warn] Could not read sms_config.json ({e}); using default profile.")
    return DEFAULT_PROFILE


USER_DATA_DIR = load_profile_dir()


def speak(text: str) -> None:
    print(f"[Voice] {text}")
    try:
        subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # Mac (2026-12-14)
    except Exception as e:
        print(f"[Voice Error] {e}")
def launch_browser(p):
    args = [
        "--start-maximized",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
    ]
    try:
        return p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            channel="chrome",
            headless=False,
            args=args,
            no_viewport=True,
        )
    except Exception:
        print("[Browser] Chrome not found, falling back to Chromium...")
        return p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            args=args,
            no_viewport=True,
        )


def wait_for_pairing(page) -> bool:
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
        input("\n[✓] Paired! Press Enter to start deleting ALL conversations (no limit)... ")

    return True


def delete_top_conversation(page, index: int) -> bool:
    """Hover first thread → Options → Move to trash / Delete → confirm."""
    try:
        first = page.locator("mws-conversation-list-item").first
        first.wait_for(timeout=8000)
        first.hover()
        time.sleep(0.5)

        options_btn = first.locator("button[aria-label^='Options for']").first
        try:
            options_btn.wait_for(timeout=2000)
            options_btn.click()
        except Exception:
            first.click()
            time.sleep(1.5)
            page.locator("button[aria-label='Conversation menu']").first.wait_for(timeout=4000)
            page.locator("button[aria-label='Conversation menu']").first.click()

        time.sleep(0.8)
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

        confirm_btn = page.locator(
            "[role='dialog'] button:has-text('Move to trash'), "
            "[role='dialog'] button:has-text('Trash'), "
            "[role='dialog'] button:has-text('Delete'), "
            "[role='dialog'] button:has-text('OK')"
        ).first
        try:
            confirm_btn.wait_for(timeout=3000)
        except Exception:
            confirm_btn = page.locator("[role='dialog'] button").first
            confirm_btn.wait_for(timeout=2000)
        confirm_btn.click()
        time.sleep(1.2)
        return True
    except Exception as ex:
        print(f"  [Error #{index}] {ex}")
        try:
            page.keyboard.press("Escape")
            time.sleep(0.5)
        except Exception:
            pass
        return False


def reload_list(page) -> int:
    print("  [Reload] Refreshing Google Messages conversation list...")
    page.goto("https://messages.google.com/web")
    try:
        page.locator("mws-conversation-list-item").first.wait_for(timeout=30000)
    except Exception:
        pass
    return page.locator("mws-conversation-list-item").count()


def main() -> None:
    os.makedirs(USER_DATA_DIR, exist_ok=True)

    print("=" * 65)
    print("  Google Messages — Delete ALL Conversations (ad-hoc, no limit)")
    print(f"  Number        : {NUMBER}")
    print(f"  Profile Folder: {USER_DATA_DIR}")
    print("  Daily suite   : NOT included — run this bat manually only")
    print("=" * 65)
    speak(f"Starting unlimited Google Messages delete for number {NUMBER}")

    with sync_playwright() as p:
        context = launch_browser(p)
        page = context.pages[0] if context.pages else context.new_page()

        print("\n[Step 1] Loading Google Messages Web...")
        page.goto("https://messages.google.com/web")

        if not wait_for_pairing(page):
            context.close()
            return

        print("\n[Step 2] Letting conversation list stabilise...")
        time.sleep(3)
        speak("Starting deletion of all messages. There is no limit.")

        deleted_count = 0
        consecutive_failures = 0
        empty_checks = 0
        # Only used to trigger a reload — never stops the run for hitting a delete count.
        FAILURES_BEFORE_RELOAD = 5
        MAX_EMPTY_CHECKS = 3

        print("[Step 3] Deleting conversations one by one until none remain...\n")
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
                new_count = reload_list(page)
                if new_count > 0:
                    print(f"  [✓] Reloaded — {new_count} conversation(s) visible. Resuming...")
                    empty_checks = 0
                else:
                    print(f"  [Info] Still empty after reload (check {empty_checks}/{MAX_EMPTY_CHECKS}).")
                continue

            empty_checks = 0
            success = delete_top_conversation(page, deleted_count + 1)
            if success:
                deleted_count += 1
                consecutive_failures = 0
                print(f"  [✓] Deleted #{deleted_count}  (remaining approx: {max(0, count - 1)})")
                if deleted_count % 50 == 0:
                    speak(f"Deleted {deleted_count} conversations so far. Continuing with no limit.")
            else:
                consecutive_failures += 1
                print(f"  [!] Failed attempt #{consecutive_failures} — will keep trying (no delete limit).")
                if consecutive_failures >= FAILURES_BEFORE_RELOAD:
                    print("  [Recover] Reloading list after repeated failures, then continuing...")
                    reload_list(page)
                    consecutive_failures = 0
                time.sleep(1)

        print("\nDone. Closing browser...")
        time.sleep(2)
        context.close()


if __name__ == "__main__":
    main()
