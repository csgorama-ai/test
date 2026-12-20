"""Delete ONLY campaign conversations from Google Messages (7249072620), on demand (user 2026-12-14).
The Bizathon campaign sends a poster image to every college, so the phone fills up fast. This deletes a conversation
only when its number is a campaign contact in the tracker (sent / failed / no RCS) with an attempt ON OR AFTER
START_DATE (hardcoded: before 14 Dec 2026 there were no bulk messages on the Mac / this phone). Saved contacts
(shown by name), personal chats, the test number and anything not in the tracker are never touched.
    python3 delete_campaign_messages.py --dry-run     # list what would be deleted, delete nothing
    python3 delete_campaign_messages.py [--max N]     # delete (default: all matching)
    python3 delete_campaign_messages.py --before-today --hard-stop-minutes 75   # scheduled (06:30, only on the
                                                      # day after a campaign day; today's chats are kept)
Pace: 2-4 s between deletions; one browser on the profile at a time (launchers check this).
"""
from __future__ import annotations
import os
import random
import re
import sqlite3
import sys
import time
from playwright.sync_api import sync_playwright
from delete_sent_messages import launch_browser, speak, USER_DATA_DIR   # same paired profile + Mac voice
START_DATE = "2026-12-14"          # hardcoded (user): campaign messages on or after this date only
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "mumbai_colleges_tracker.db")
LOG_DIR = os.path.join(HERE, "logs_and_reports")
DRY = "--dry-run" in sys.argv
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 0
BEFORE_TODAY = "--before-today" in sys.argv        # 2026-12-14: scheduled cleanup leaves today's chats alone
STOP_AT = (time.time() + float(sys.argv[sys.argv.index("--hard-stop-minutes") + 1]) * 60
           if "--hard-stop-minutes" in sys.argv else 0)
def campaign_numbers() -> set[str]:
    """10-digit numbers of campaign contacts attempted on or after START_DATE (test numbers excluded)."""
    c = sqlite3.connect(DB_FILE, timeout=30)
    rows = c.execute("""SELECT DISTINCT k.mobile_formatted FROM campaign_deliveries d JOIN candidates k ON k.id = d.candidate_id
                        WHERE k.is_test = 0 AND d.sent_time IS NOT NULL AND date(d.sent_time) >= date(?)
                          AND (? = 0 OR date(d.sent_time) < date('now', 'localtime'))""",
                     (START_DATE, 1 if BEFORE_TODAY else 0)).fetchall()
    tests = {re.sub(r"\D", "", r[0] or "")[-10:] for r in c.execute("SELECT mobile_formatted FROM candidates WHERE is_test = 1")}
    c.close()
    return {re.sub(r"\D", "", r[0] or "")[-10:] for r in rows if r[0]} - tests - {""}
# 2026-12-17: once the colleges are saved in Google Contacts (make_google_contacts_csv.py), a chat shows
# 'PHC <college> 1234' instead of the number. Only names with that prefix are mapped back to their number;
# every other saved contact (Sandeep's own) is still never touched.
try:
    from college_contact_names import PREFIX as CONTACT_PREFIX, name_to_number
    CONTACT_NUMBERS = name_to_number(DB_FILE)
except Exception:
    CONTACT_PREFIX, CONTACT_NUMBERS = "PHC ", {}


def item_number(item) -> str:
    """The number a conversation shows as its title; a 'PHC ...' college contact gives its number; '' otherwise."""
    try:
        title = (item.inner_text(timeout=3000) or "").strip().splitlines()[0]
    except Exception:
        return ""
    if title.startswith(CONTACT_PREFIX):
        return CONTACT_NUMBERS.get(title.strip(), "")
    digits = re.sub(r"\D", "", title)
    return digits[-10:] if len(digits) >= 10 and not re.search(r"[A-Za-z]", title) else ""
def delete_item(page, item) -> bool:
    """Hover the conversation -> Options -> Delete -> confirm."""
    try:
        item.scroll_into_view_if_needed(timeout=4000)
        item.hover(); time.sleep(0.5)
        opt = item.locator("button[aria-label^='Options for']").first
        opt.wait_for(timeout=3000); opt.click(); time.sleep(0.8)
        page.locator("[role='menuitem']:has-text('Delete'), button:has-text('Delete'), "
                     "[role='menuitem']:has-text('Move to trash'), button:has-text('Move to trash')").first.click(timeout=4000)
        time.sleep(0.8)
        page.locator("[role='dialog'] button:has-text('Delete'), [role='dialog'] button:has-text('Move to trash'), "
                     "[role='dialog'] button:has-text('OK')").first.click(timeout=4000)
        time.sleep(1.2)
        return True
    except Exception as e:
        print(f"  [Error] {str(e).splitlines()[0][:100]}")
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return False
def main() -> int:
    targets = campaign_numbers()
    print("=" * 65)
    print(f"  Delete CAMPAIGN conversations only ({'DRY RUN - nothing deleted' if DRY else 'LIVE'})")
    print(f"  Campaign contacts attempted since {START_DATE}: {len(targets)}")
    print("=" * 65)
    os.makedirs(LOG_DIR, exist_ok=True)
    log = open(os.path.join(LOG_DIR, f"delete_campaign_{time.strftime('%Y%m%d_%H%M%S')}.log"), "a", encoding="utf-8")
    if not targets:
        print("Nothing to delete."); return 0
    with sync_playwright() as p:
        ctx = launch_browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://messages.google.com/web/conversations")
        try:
            page.locator("mws-conversation-list-item").first.wait_for(timeout=30000)
        except Exception:
            print("[!] Conversation list not visible - is the phone paired? (launchers/1_Pair_Google_Messages.command)")
            ctx.close(); return 2
        time.sleep(3)
        done, kept, deleted, idle = set(), set(), 0, 0
        while idle < 3 and not (MAX and deleted >= MAX):
            if STOP_AT and time.time() > STOP_AT:
                print("[Hard stop] time limit reached - the rest is deleted next time"); break
            items = page.locator("mws-conversation-list-item")
            hit = None
            for i in range(items.count()):
                it = items.nth(i)
                n = item_number(it)
                key = n or f"name:{i}:{(it.inner_text(timeout=2000) or '')[:30]}"
                if n and n in targets and n not in done:
                    hit = (it, n); break
                kept.add(key)
            if hit:
                idle = 0
                it, n = hit
                done.add(n)
                if DRY:
                    print(f"  would delete {n}"); log.write(f"DRY {n}\n")
                    continue
                if delete_item(page, it):
                    deleted += 1
                    print(f"  [✓] deleted #{deleted}: {n}"); log.write(f"DELETED {n}\n"); log.flush()
                    time.sleep(random.uniform(2, 4))
                continue
            # nothing matching in view: load older conversations
            before = items.count()
            more = page.get_by_role("button", name=re.compile(r"load more", re.I))
            if more.count() and more.first.is_visible():
                try:
                    more.first.click(timeout=5000)
                except Exception:
                    more.first.evaluate("b => { b.scrollIntoView({block: 'center'}); b.click(); }")
                time.sleep(3)
            else:
                try:
                    items.last.scroll_into_view_if_needed(timeout=3000); time.sleep(3)
                except Exception:
                    pass
            idle = idle + 1 if page.locator("mws-conversation-list-item").count() <= before else 0
        msg = (f"DRY RUN: {len(done)} campaign conversation(s) would be deleted" if DRY else
               f"Deleted {deleted} campaign conversation(s)") + f"; {len(kept)} other conversation(s) left untouched."
        print("\n" + msg); log.write(msg + "\n"); log.close()
        if not DRY:
            speak(f"Deleted {deleted} campaign conversations.")
        ctx.close()
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
