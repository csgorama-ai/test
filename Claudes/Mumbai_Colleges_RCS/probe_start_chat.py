"""One-off probe (2026-12-17): what does Google Messages Web show after Start chat + typing a number?
Opens phone 1's profile ONCE, types the number key by key, waits, saves screenshots + the visible rows / buttons.
Sends NOTHING (no Enter, no click on any result row). Then closes the browser."""
import json, os, random, sys, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "logs_and_reports")
NUMBER = sys.argv[1] if len(sys.argv) > 1 else "9424125074"

DUMP_JS = """() => {
  const vis = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const pick = sel => [...document.querySelectorAll(sel)].filter(vis).slice(0, 25).map(e => ({
      tag: e.tagName.toLowerCase(), role: e.getAttribute('role'), aria: e.getAttribute('aria-label'),
      text: (e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 90)}));
  return {url: location.href,
          inputs: pick('input, [contenteditable=true], textarea'),
          buttons: pick('button'),
          rows: pick('[role=option], [role=listitem], mws-contact-row, mw-contact-row, [class*=contact], [class*=send-to], [class*=sendto]'),
          customTags: [...new Set([...document.querySelectorAll('*')].map(e => e.tagName.toLowerCase()).filter(t => t.includes('-')))].slice(0, 80)};
}"""

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(os.path.join(HERE, "user_data_sms"), channel="chrome", headless=False,
                                               args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
                                               no_viewport=True)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://messages.google.com/web/conversations")
    page.locator("mws-conversation-list-item").first.wait_for(timeout=45000)
    time.sleep(random.uniform(6, 9))
    page.get_by_role("button", name="Start chat").click()
    time.sleep(3)
    box = page.locator("input[placeholder*='Type a name'], input[placeholder*='phone number'], input[aria-label*='Contact search'], input[type='text']").first
    box.click()
    for ch in NUMBER:
        box.press_sequentially(ch); time.sleep(random.uniform(0.06, 0.14))
    for wait in (2, 6):
        time.sleep(wait)
        page.screenshot(path=os.path.join(OUT, f"probe_startchat_after_{wait}s.png"))
        with open(os.path.join(OUT, f"probe_startchat_after_{wait}s.json"), "w") as f:
            json.dump(page.evaluate(DUMP_JS), f, indent=1)
    print("probe saved")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    ctx.close()
