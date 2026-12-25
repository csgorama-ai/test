"""Delete (leave) EVERY chat in Telegram's "Archived Chats" (user 2026-12-23). Microsoft Edge, profile edge_profile,
port 9241 (same browser as delete_folder_edge.py). Opens Archived Chats, lists it (log), then for each chat:
right-click -> Delete Chat / Leave Channel / Delete Group ... -> confirm ("Delete for me" only on this account).
Always kept: Saved Messages, SandeepMacbookAlerts (the alert bot). Works ONLY inside the Archived list: before every
deletion it checks that the Archived view is still the one shown, so nothing from the main chat list is touched.
Human pace: 0.6-1.8 s before clicks, 6-12 s between deletions.
    python3 delete_archived_edge.py --dry-run        # list only
    python3 delete_archived_edge.py [--max N]        # delete
Log: logs/edge_archived_<time>.log
"""
from __future__ import annotations
import random, re, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PORT = 9241
URL = "https://web.telegram.org/k/"
DRY = "--dry-run" in sys.argv
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 0
LOG = HERE / "logs" / f"edge_archived_{time.strftime('%Y%m%d_%H%M%S')}.log"
KEEP = re.compile(r"^(saved messages|sandeepmacbookalerts|archived chats)$", re.I)
MENU_RX = r"^(Delete|Leave) (Chat|Channel|Group)$|^Delete and leave$|^Delete$"
CONFIRM_RX = r"^(Delete( chat| channel| group| for me| and leave)?|Leave( channel| group)?)$"

# rows of the chat list that is in the ACTIVE sidebar tab (the Archived view slides in as its own tab)
ROWS = """() => {
  const lists = [...document.querySelectorAll('.chatlist')].filter(l => l.getClientRects().length && !l.closest('.sidebar-search'));
  const inArchive = lists.filter(l => l.closest('#chats-archived-container.active'));   // the Archived Chats panel only
  const use = inArchive.length ? inArchive : [];
  const out = [];
  use.forEach(l => [...l.querySelectorAll('.chatlist-chat')].filter(e => e.getClientRects().length).forEach(e => {
    e.setAttribute('data-ar', String(out.length));
    out.push({i: out.length, peer: e.getAttribute('data-peer-id') || '',
              title: ((e.querySelector('.peer-title') || {}).innerText || '').trim()}); }));
  return out; }"""
IN_ARCHIVE = """() => { const c = document.querySelector('#chats-archived-container.active');
  return !!(c && c.getClientRects().length && c.getBoundingClientRect().width > 100); }"""
CLICK = """(rx) => { const r = new RegExp(rx, 'i');
  const el = [...document.querySelectorAll('.btn-menu-item, .popup button, .popup .popup-button, button')].filter(e => e.getClientRects().length)
    .find(e => r.test(((e.innerText || '').trim() || e.textContent || '').replace(/[\\ue000-\\uf8ff]/g, '').trim()));
  if (!el) return ''; const b = el.getBoundingClientRect(); return (b.x + b.width / 2) + ',' + (b.y + b.height / 2); }"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def click(page, rx):
    pos = page.evaluate(CLICK, rx)
    if not pos:
        return False
    x, y = (float(v) for v in pos.split(","))
    pause(0.6, 1.8); page.mouse.click(x, y)
    return True


def open_archived(page) -> bool:
    page.goto(URL); page.wait_for_selector(".chatlist .chatlist-chat", timeout=60000); pause(6, 10)
    # 1) the "Archived Chats" row at the top of the chat list
    row = page.locator(".chatlist .chatlist-chat:visible", has_text=re.compile(r"^\s*Archived Chats", re.I))
    if row.count():
        pause(0.6, 1.8); row.first.click(); pause(3, 5)
    else:
        # 2) main menu (three lines) -> Archived Chats
        menu = page.locator(".sidebar-header .btn-menu-toggle:visible, .sidebar-tools-button:visible")
        if menu.count():
            pause(0.6, 1.8); menu.first.click(); pause(1, 2)
            click(page, r"^Archived( Chats)?$"); pause(3, 5)
    return bool(page.evaluate(IN_ARCHIVE)) and bool(page.evaluate(ROWS))


def main():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3).read()
    except Exception:
        subprocess.Popen(["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                          f"--user-data-dir={HERE / 'edge_profile'}", f"--remote-debugging-port={PORT}",
                          "--no-first-run", "--hide-crash-restore-bubble", URL],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(12)
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        page = next((pg for c in b.contexts for pg in c.pages if "telegram" in pg.url), None) or b.contexts[0].new_page()
        if not open_archived(page):
            page.screenshot(path=str(HERE / "logs" / "archived_not_open.png"))
            log("Archived Chats could not be opened (or the list was not recognised) - nothing deleted "
                "(screenshot logs/archived_not_open.png)")
            return 2
        # list the whole archive first (scroll through it)
        names, seen = [], set()
        for _ in range(200):
            for r in page.evaluate(ROWS):
                if r["peer"] not in seen:
                    seen.add(r["peer"]); names.append(r["title"])
            moved = page.evaluate("""() => { const it = [...document.querySelectorAll('[data-ar]')];
              let q = it.length ? it[it.length - 1].parentElement : null;
              while (q && !(q.scrollHeight > q.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(q).overflowY))) q = q.parentElement;
              if (!q) return false; const b = q.scrollTop; q.scrollTop = b + q.clientHeight * 0.8; return Math.abs(q.scrollTop - b) > 5; }""")
            time.sleep(2)
            if not moved:
                break
        keep = [n for n in names if KEEP.match(n)]
        log(f"{'DRY RUN' if DRY else 'LIVE'}: Archived Chats holds {len(names)} chat(s)"
            + (f" (kept: {', '.join(keep)})" if keep else "") + ": " + "; ".join(names))
        page.screenshot(path=str(HERE / "logs" / "archived_list.png"))
        if DRY:
            return 0
        page.evaluate("""() => { const it = [...document.querySelectorAll('[data-ar]')];
          let q = it.length ? it[0].parentElement : null;
          while (q && !(q.scrollHeight > q.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(q).overflowY))) q = q.parentElement;
          if (q) q.scrollTop = 0; }""")
        time.sleep(3)
        done, left = 0, set()
        for _ in range(3000):
            if MAX and done >= MAX:
                break
            if not page.evaluate(IN_ARCHIVE):            # safety: never work outside the Archived view
                log("the Archived view is no longer shown - stopping (nothing outside Archived is touched)")
                break
            rows = []
            for _w in range(4):                          # the list can look empty for a moment after a deletion
                rows = [r for r in page.evaluate(ROWS) if r["peer"] not in left and not KEEP.match(r["title"])]
                if rows:
                    break
                time.sleep(3)
            if not rows:
                break
            r = rows[0]
            try:
                row = page.locator(f"[data-ar='{r['i']}']").first
                row.scroll_into_view_if_needed(timeout=5000); pause(0.6, 1.8)
                row.click(button="right"); pause(0.8, 1.5)
                if not click(page, MENU_RX):
                    page.keyboard.press("Escape"); left.add(r["peer"]); log(f"  no delete / leave option - left: {r['title']}"); continue
                pause(1, 2)
                if not click(page, CONFIRM_RX):
                    page.keyboard.press("Escape"); left.add(r["peer"]); log(f"  no confirm - left: {r['title']}"); continue
                still = True
                for _w in range(10):                     # Telegram can take several seconds to remove the row
                    time.sleep(1)
                    still = any(x["peer"] == r["peer"] for x in page.evaluate(ROWS)) if r["peer"] else False
                    if not still:
                        break
                if still:      # 2026-12-24: e.g. "Interns" (a group) stayed after DELETE GROUP - skip it, do not loop
                    page.keyboard.press("Escape"); left.add(r["peer"])
                    log(f"  NOT deleted (still in the list) - skipped: {r['title']}")
                    pause(2, 4); continue
                done += 1
                log(f"  [deleted #{done}] {r['title']}")
                pause(6, 12)
            except Exception as e:
                left.add(r["peer"]); log(f"  failed: {r['title']}: {str(e).splitlines()[0][:80]}")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
        log(f"DONE: Archived Chats: deleted / left {done}, could not {len(left)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
