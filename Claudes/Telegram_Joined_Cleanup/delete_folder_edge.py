"""Delete (leave) every chat in ONE Telegram folder tab, e.g. "Books /Movie" (user 2026-12-19: "delete movie
channel", "delete Books channels"). Microsoft Edge, profile edge_profile, port 9241.
Lists the folder first (log), then for each chat: right-click -> Delete Channel / Leave Channel / Delete Group /
Delete Chat -> confirm. Kept: Saved Messages, SandeepMacbookAlerts. Stops when the folder is empty or nothing more
can be deleted.   python3 delete_folder_edge.py --folder "Books" [--dry-run]
Log: logs/edge_folder_<time>.log
"""
from __future__ import annotations
import random, re, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PORT = 9241
URL = "https://web.telegram.org/k/"
FOLDER = sys.argv[sys.argv.index("--folder") + 1] if "--folder" in sys.argv else "Books"
DRY = "--dry-run" in sys.argv
# --only REGEX: delete only chats whose name matches (user 2026-12-19: the Books + Movie channels, not the rest)
ONLY = re.compile(sys.argv[sys.argv.index("--only") + 1], re.I) if "--only" in sys.argv else None
LOG = HERE / "logs" / f"edge_folder_{time.strftime('%Y%m%d_%H%M%S')}.log"
KEEP = re.compile(r"^(saved messages|sandeepmacbookalerts)$", re.I)
ROWS = """() => [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length && !e.closest('.sidebar-search'))
  .map((e, i) => { e.setAttribute('data-fd', String(i));
    return {i, peer: e.getAttribute('data-peer-id') || '', title: ((e.querySelector('.peer-title') || {}).innerText || '').trim()}; })"""
CLICK = """(rx) => { const r = new RegExp(rx, 'i');
  const el = [...document.querySelectorAll('.btn-menu-item, .popup button, .popup .popup-button, button')].filter(e => e.getClientRects().length)
    .find(e => r.test(((e.innerText || '').trim() || e.textContent || '').replace(/[\\ue000-\\uf8ff]/g, '').trim()));
  if (!el) return ''; const b = el.getBoundingClientRect(); return (b.x + b.width / 2) + ',' + (b.y + b.height / 2); }"""
MENU_RX = r"^(Delete|Leave) (Chat|Channel|Group)$|^Delete and leave$|^Delete$"
CONFIRM_RX = r"^(Delete( chat| channel| group| for me| and leave)?|Leave( channel| group)?)$"


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def click(page, rx):
    pos = page.evaluate(CLICK, rx)
    if not pos:
        return False
    x, y = (float(v) for v in pos.split(","))
    time.sleep(random.uniform(0.2, 0.5)); page.mouse.click(x, y)
    return True


def open_folder(page):
    page.goto(URL); page.wait_for_selector(".chatlist .chatlist-chat", timeout=60000); time.sleep(8)
    tab = page.locator(".menu-horizontal-div-item:visible", has_text=re.compile(r"^\s*" + re.escape(FOLDER), re.I))
    if not tab.count():
        return False
    tab.first.click(); time.sleep(4)
    # start at the TOP of the list (the oldest-chats run leaves it at the bottom)
    page.evaluate("""() => { const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length);
      let p = it.length ? it[0].parentElement : null;
      while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
      if (p) p.scrollTop = 0; }""")
    time.sleep(3)
    return True


def main():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3).read()
    except Exception:
        subprocess.Popen(["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                          f"--user-data-dir={HERE / 'edge_profile'}", f"--remote-debugging-port={PORT}",
                          "--no-first-run", URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(12)
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        page = next((pg for c in b.contexts for pg in c.pages if "telegram" in pg.url), None) or b.contexts[0].new_page()
        if not open_folder(page):
            log(f"folder tab '{FOLDER}' not found"); return 2
        first = page.evaluate(ROWS)
        log(f"{'DRY RUN' if DRY else 'LIVE'}: folder '{FOLDER}' shows {len(first)} chat(s): " + "; ".join(r["title"] for r in first))
        if DRY:
            return 0
        done, left = 0, set()
        stuck = 0
        for _ in range(3000):
            rows = [r for r in page.evaluate(ROWS) if r["peer"] not in left and not KEEP.match(r["title"])
                    and (ONLY is None or ONLY.search(r["title"]))]
            if not rows:
                # 2026-12-19: no match on screen - scroll down one screen; stop at the end of the list
                moved = page.evaluate("""() => { const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length && !e.closest('.sidebar-search'));
                  let p = it.length ? it[it.length - 1].parentElement : null;
                  while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
                  if (!p) return false; const b = p.scrollTop; p.scrollTop = b + p.clientHeight * 0.8; return Math.abs(p.scrollTop - b) > 5; }""")
                time.sleep(2.5)
                if not moved:
                    stuck = locals().get("stuck", 0) + 1
                    if stuck >= 4:
                        break
                else:
                    stuck = 0
                continue
            r = rows[0]
            try:
                row = page.locator(f".chatlist .chatlist-chat[data-fd='{r['i']}']").first
                row.scroll_into_view_if_needed(timeout=5000); time.sleep(0.3)
                row.click(button="right"); time.sleep(0.8)
                if not click(page, MENU_RX):
                    page.keyboard.press("Escape"); left.add(r["peer"]); log(f"  no delete / leave option - left: {r['title']}"); continue
                time.sleep(1.0)
                if not click(page, CONFIRM_RX):
                    page.keyboard.press("Escape"); left.add(r["peer"]); log(f"  no confirm - left: {r['title']}"); continue
                time.sleep(1.5); done += 1
                log(f"  [deleted #{done}] {r['title']}")
                time.sleep(random.uniform(1.5, 3))
            except Exception as e:
                left.add(r["peer"]); log(f"  failed: {r['title']}: {str(e).splitlines()[0][:80]}")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
        log(f"DONE: folder '{FOLDER}': deleted / left {done}, could not {len(left)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
