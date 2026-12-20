"""Print job/apply links and apply-like buttons on given pages."""
import re, sys
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page()
    for u in sys.argv[1:]:
        pg.goto(u, wait_until="domcontentloaded", timeout=45000)
        pg.wait_for_timeout(6000)
        hs = pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href)")
        print("==", u, "->", pg.url[:90])
        print("  links:", [h for h in dict.fromkeys(hs) if re.search(r"job|apply|position|opening", h, re.I)][:8])
        print("  buttons:", [t.strip()[:30] for t in pg.locator("a:visible, button:visible").all_inner_texts() if re.search("apply|interest", t, re.I)][:6])
    b.close()
