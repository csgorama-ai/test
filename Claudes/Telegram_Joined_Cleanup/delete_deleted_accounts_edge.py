"""Delete every Telegram chat named "Deleted Account" (user 2026-12-18/19, task 41) - in Microsoft Edge.
Edge (own profile Telegram_Joined_Cleanup/edge_profile, logged in once by QR) runs next to the Firefox joined-chat
cleanup. Route that works for these chats: chat LIST right-click -> "Delete Chat" -> confirm "Delete" (for me).
Only rows whose title is exactly "Deleted Account" are touched. Human pace: 0.6-1.8 s before clicks, 8-15 s between
deletions. Scrolls the list one screen at a time from the top; a fresh page every 40 deletions.
    python3 delete_deleted_accounts_edge.py [--dry-run] [--max N] [--hard-stop-minutes M]
Log: logs/edge_deleted_<time>.log
"""
from __future__ import annotations
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PROFILE = HERE / "edge_profile"
PORT = 9241
URL = "https://web.telegram.org/k/"
EDGE = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
DRY = "--dry-run" in sys.argv
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 0
STOP_AT = time.time() + 60 * float(sys.argv[sys.argv.index("--hard-stop-minutes") + 1]
                                    if "--hard-stop-minutes" in sys.argv else 600)
LOG = HERE / "logs" / f"edge_deleted_{time.strftime('%Y%m%d_%H%M%S')}.log"
TITLE_RE = re.compile(r"^deleted account$", re.I)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def ensure_edge():
    try:
        import urllib.request
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3).read()
        return
    except Exception:
        pass
    PROFILE.mkdir(exist_ok=True)
    subprocess.Popen([EDGE, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}", "--no-first-run",
                      "--no-default-browser-check", URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(10)


ROWS_JS = """() => [...document.querySelectorAll('.chatlist .chatlist-chat')]
  .filter(e => e.getClientRects().length && !e.closest('.sidebar-search, .search-super'))
  .map((e, i) => { e.setAttribute('data-dd', String(i));
     const t = (e.querySelector('.peer-title, .row-title, .user-title') || {}).innerText || '';
     return {i, peer: e.getAttribute('data-peer-id') || '', title: t.trim()}; })"""
SCROLL_JS = """(top) => {
  const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length && !e.closest('.sidebar-search'));
  let p = it.length ? it[it.length - 1].parentElement : null;
  while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  if (!p) return false;
  const b = p.scrollTop; p.scrollTop = top ? 0 : b + p.clientHeight * 0.8; return Math.abs(p.scrollTop - b) > 5; }"""
MENU_CLICK_JS = """(rx) => { const r = new RegExp(rx, 'i');
  const el = [...document.querySelectorAll('.btn-menu-item, .popup button, .popup .popup-button, button')]
    .filter(e => e.getClientRects().length)
    .find(e => r.test(((e.innerText || '').trim() || e.textContent || '').replace(/[\\ue000-\\uf8ff]/g, '').trim()));
  return el ? (el.getBoundingClientRect().x + el.getBoundingClientRect().width / 2) + ',' +
              (el.getBoundingClientRect().y + el.getBoundingClientRect().height / 2) : ''; }"""


def click_text(page, rx) -> bool:
    pos = page.evaluate(MENU_CLICK_JS, rx)
    if not pos:
        return False
    x, y = (float(v) for v in pos.split(","))
    pause(0.6, 1.8)
    page.mouse.click(x, y)
    return True


def fresh(page):
    page.goto(URL)
    page.wait_for_selector(".chatlist .chatlist-chat", timeout=60000)
    pause(6, 10)
    # close a leftover search and pick the "All" folder
    if page.evaluate("() => !!document.querySelector('.sidebar-search.active')"):
        b = page.locator(".sidebar-header .sidebar-back-button:visible")
        if b.count():
            b.first.click(); pause(2, 3)
    tab = page.locator(".menu-horizontal-div-item:visible", has_text=re.compile(r"^\s*All", re.I))
    if tab.count():
        pause(0.6, 1.8); tab.first.click(); pause(3, 5)
    page.evaluate(SCROLL_JS, True); pause(3, 5)


def main() -> int:
    ensure_edge()
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        ctx = b.contexts[0]
        page = next((pg for pg in ctx.pages if "telegram" in pg.url), None) or ctx.new_page()
        fresh(page)
        if not page.evaluate(ROWS_JS):
            log("chat list not visible - is Telegram Web logged in in Edge?"); return 3
        log(f"{'DRY RUN' if DRY else 'LIVE'} (Edge): deleting chats named 'Deleted Account' (max {MAX or 'all'})")
        seen, deleted, failed, idle, since_fresh = set(), 0, 0, 0, 0
        found = 0              # 2026-12-19: Deleted Account chats seen this pass (0 = really none left)
        errors = 0
        while idle < 4:
            if time.time() > STOP_AT:
                log("hard stop: time limit reached"); break
            if MAX and (deleted if not DRY else len(seen)) >= MAX:
                break
            try:
                rows = page.evaluate(ROWS_JS)
            except Exception as e:   # 2026-12-19: page gone / reloading - reload once, never end the pass silently
                errors += 1
                log(f"  page error: {str(e).splitlines()[0][:90]} - reloading")
                if errors > 5:
                    log("  ERROR - 5 page errors, pass ended early"); break
                try:
                    fresh(page)
                except Exception as e2:
                    log(f"  ERROR - reload failed: {str(e2).splitlines()[0][:90]}"); break
                continue
            hit = next((r for r in rows if TITLE_RE.match(r["title"]) and (r["peer"] or r["i"]) not in seen), None)
            if not hit:
                moved = page.evaluate(SCROLL_JS, False)
                pause(3, 5)
                idle = 0 if moved else idle + 1
                continue
            idle = 0
            seen.add(hit["peer"] or hit["i"]); found += 1
            if DRY:
                log(f"  would delete: Deleted Account (peer {hit['peer']})"); continue
            row = page.locator(f".chatlist .chatlist-chat[data-dd='{hit['i']}']").first
            try:
                row.scroll_into_view_if_needed(timeout=4000); pause(0.6, 1.8)
                row.click(button="right"); pause(1.2, 2)
                if not click_text(page, r"^Delete( chat)?$"):
                    page.keyboard.press("Escape"); failed += 1
                    log(f"  no 'Delete Chat' in the menu (peer {hit['peer']})"); continue
                pause(1.5, 2.5)
                if not click_text(page, r"^Delete( chat| for me)?$"):
                    page.keyboard.press("Escape"); failed += 1
                    log(f"  no confirm button (peer {hit['peer']})"); continue
                pause(2, 3)
                deleted += 1; since_fresh += 1
                log(f"  [deleted #{deleted}] Deleted Account (peer {hit['peer']})")
                pause(8, 15)
            except Exception as e:
                failed += 1
                log(f"  failed (peer {hit['peer']}): {str(e).splitlines()[0][:90]}")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
            if failed >= 15 and deleted == 0:
                log("  15 failures and nothing deleted - stopping"); break
            if since_fresh >= 40:
                log("  fresh page")
                try:
                    fresh(page)
                except Exception as e:
                    log(f"  ERROR - reload failed: {str(e).splitlines()[0][:90]}"); break
                since_fresh = 0; seen.clear()
        log(f"DONE: {'would delete' if DRY else 'deleted'} {len(seen) if DRY else deleted}, failed {failed}, found {found}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
