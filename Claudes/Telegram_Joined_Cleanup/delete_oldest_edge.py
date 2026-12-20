"""Delete the OLDEST Telegram chats, from the bottom of the chat list upwards, whatever they are (user 2026-12-19,
task 47: "I'm prepared to take a risk"). In Microsoft Edge (profile edge_profile, debug port 9241, logged in).
- Scrolls to the very bottom of the "All" list (oldest chats), then deletes the bottom chat, again and again.
- Telegram message after every 100 deleted; HARD STOP at --max (default 500), then Sandeep decides.
- Always kept (guard): Saved Messages, Archived Chats, pinned chats, SandeepMacbookAlerts (the alert bot),
  BotFather, Telegram. Deletes "for me" only; groups / channels: "Delete Group" / "Leave" (user: whatever they are).
- Pace (user 2026-12-19: faster, exception to the human-speed rule): 0.2-0.5 s before clicks, 1.5-3 s between deletions;
  stops at once if Telegram shows a rate limit. Reload only if the page stops responding.
    python3 delete_oldest_edge.py [--dry-run] [--max 500]
Log: logs/edge_oldest_<time>.log
"""
from __future__ import annotations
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
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 500
REPORT_EVERY = 100
LOG = HERE / "logs" / f"edge_oldest_{time.strftime('%Y%m%d_%H%M%S')}.log"
KEEP_RE = re.compile(r"^(saved messages|archived chats|sandeepmacbookalerts|botfather|telegram)$", re.I)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def tg(title, body):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:
        log(f"  telegram not sent: {e}")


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
  .map((e, i) => { e.setAttribute('data-od', String(i));
     const t = (e.querySelector('.peer-title, .row-title, .user-title') || {}).innerText || '';
     const pinned = !!e.querySelector('.is-pinned, .dialog-pinned, [class*=pinned]');
     return {i, peer: e.getAttribute('data-peer-id') || '', title: t.trim(), pinned,
             y: e.getBoundingClientRect().y}; })"""
BOTTOM_JS = """() => {
  const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length && !e.closest('.sidebar-search'));
  let p = it.length ? it[it.length - 1].parentElement : null;
  while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  if (!p) return -1;
  p.scrollTop = p.scrollHeight; return Math.round(p.scrollHeight); }"""
CLICK_JS = """(rx) => { const r = new RegExp(rx, 'i');
  const el = [...document.querySelectorAll('.btn-menu-item, .popup button, .popup .popup-button, button')]
    .filter(e => e.getClientRects().length)
    .find(e => r.test(((e.innerText || '').trim() || e.textContent || '').replace(/[\\ue000-\\uf8ff]/g, '').trim()));
  if (!el) return '';
  const b = el.getBoundingClientRect(); return (b.x + b.width / 2) + ',' + (b.y + b.height / 2); }"""


def click_text(page, rx) -> bool:
    pos = page.evaluate(CLICK_JS, rx)
    if not pos:
        return False
    x, y = (float(v) for v in pos.split(","))
    pause(0.2, 0.5)          # 2026-12-19 user: faster for Telegram (exception to the human-speed rule)
    page.mouse.click(x, y)
    return True


def to_bottom(page):
    """Keep scrolling to the end until the list stops growing (all older chats loaded)."""
    last, same = -2, 0
    for _ in range(400):
        h = page.evaluate(BOTTOM_JS)
        time.sleep(random.uniform(1.2, 2.0))
        if h == last:
            same += 1
            if same >= 4:
                return
        else:
            same, last = 0, h


def fresh(page):
    page.goto(URL)
    page.wait_for_selector(".chatlist .chatlist-chat", timeout=60000)
    pause(6, 10)
    if page.evaluate("() => !!document.querySelector('.sidebar-search.active')"):
        b = page.locator(".sidebar-header .sidebar-back-button:visible")
        if b.count():
            b.first.click(); pause(2, 3)
    tab = page.locator(".menu-horizontal-div-item:visible", has_text=re.compile(r"^\s*All", re.I))
    if tab.count():
        pause(0.6, 1.8); tab.first.click(); pause(3, 5)
    to_bottom(page)


def main() -> int:
    ensure_edge()
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        ctx = b.contexts[0]
        page = next((pg for pg in ctx.pages if "telegram" in pg.url), None) or ctx.new_page()
        fresh(page)
        log(f"{'DRY RUN' if DRY else 'LIVE'} (Edge): deleting the OLDEST chats from the bottom, up to {MAX}")
        deleted, failed, skipped, since_fresh = 0, 0, set(), 0
        page_err = 0
        while deleted < MAX:
            try:
                rows = page.evaluate(ROWS_JS)
            except Exception as e:
                log(f"  page error: {str(e).splitlines()[0][:90]} - reloading")
                page_err += 1            # 2026-12-19: page errors no longer count as failed chats (stopped the run at 17:30)
                if page_err > 40:
                    log("  [STOP] 40 page errors - Telegram Web keeps closing"); break
                # 2026-12-19: the reload itself crashed at 15:14 and ended the run; reconnect to Edge and retry
                for _try in range(3):
                    try:
                        if page.is_closed():
                            page = next((pg for c in b.contexts for pg in c.pages if "telegram" in pg.url), None) \
                                   or b.contexts[0].new_page()
                        fresh(page); break
                    except Exception as e2:
                        log(f"  reload failed ({str(e2).splitlines()[0][:60]}) - retrying")
                        time.sleep(10)
                        try:
                            page = b.contexts[0].new_page()
                        except Exception:
                            pass
                continue
            rows = sorted(rows, key=lambda r: r["y"])
            cand = [r for r in reversed(rows)                     # bottom first = oldest
                    if (r["peer"] or r["title"]) not in skipped]
            hit = None
            for r in cand:
                if KEEP_RE.match(r["title"]) or r["pinned"]:
                    skipped.add(r["peer"] or r["title"]); log(f"  kept: {r['title'][:40]}"); continue
                hit = r; break
            if not hit:
                # 2026-12-19: every chat on screen is a kept one (channels, pinned...) - move up one screen and go on;
                # stop only when the list cannot move up any more
                moved = page.evaluate("""() => {
                  const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length);
                  let p = it.length ? it[0].parentElement : null;
                  while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
                  if (!p) return false; const b = p.scrollTop; p.scrollTop = b - p.clientHeight * 0.7; return Math.abs(p.scrollTop - b) > 5; }""")
                time.sleep(2.5)
                if not moved:
                    log("  reached the top - nothing more to delete - stopping"); break
                continue
            if DRY:
                skipped.add(hit["peer"] or hit["title"]); deleted += 1
                log(f"  would delete #{deleted}: {hit['title'][:50]}")
                continue
            row = page.locator(f".chatlist .chatlist-chat[data-od='{hit['i']}']").first
            try:
                row.scroll_into_view_if_needed(timeout=5000); pause(0.2, 0.5)
                row.click(button="right"); pause(0.6, 1.0)
                if not click_text(page, r"^(Delete( chat| group| and leave)?|Leave (group|channel))$"):   # 2026-12-19: groups / channels too
                    page.keyboard.press("Escape")
                    skipped.add(hit["peer"] or hit["title"]); failed += 1
                    log(f"  no 'Delete Chat' (group / channel?) - left: {hit['title'][:40]}")
                    continue
                pause(0.8, 1.3)
                if not click_text(page, r"^(Delete( chat| for me| group| and leave)?|Leave( group| channel)?)$"):
                    page.keyboard.press("Escape")
                    skipped.add(hit["peer"] or hit["title"]); failed += 1
                    log(f"  no confirm button - left: {hit['title'][:40]}")
                    continue
                pause(1.0, 1.6)
                deleted += 1; since_fresh += 1
                log(f"  [deleted #{deleted}] {hit['title'][:50]}")
                if deleted % REPORT_EVERY == 0:
                    tg(f"Telegram oldest chats: {deleted} deleted",
                       f"ACTION: have a look at the Edge window. {'Stopping now (hard stop ' + str(MAX) + ').' if deleted >= MAX else 'Continuing up to ' + str(MAX) + '.'}")
                pause(1.5, 3)        # 2026-12-19 user: was 6-12 s
                body = page.evaluate("() => (document.body.innerText || '').slice(0, 3000)")
                if re.search(r"too many (requests|attempts)|flood|try again later|temporarily", body, re.I):
                    log("  [STOP] Telegram shows a rate limit - stopping (wait 45 min before any retry)")
                    tg("Telegram oldest chats: STOPPED by Telegram", f"Telegram showed a rate limit after {deleted} deleted. Nothing more is done.")
                    break
            except Exception as e:
                skipped.add(hit["peer"] or hit["title"]); failed += 1
                log(f"  failed: {hit['title'][:40]}: {str(e).splitlines()[0][:80]}")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
            # 2026-12-19 user: delete sequentially from wherever the bottom is - no routine reload / re-scroll;
            # just nudge to the end so older chats keep loading as the list gets shorter
            pass   # 2026-12-19: no jump to the bottom here - the list closes up by itself after a deletion
        log(f"DONE: deleted {deleted}, failed / left {failed}")
        if not DRY and deleted < MAX:
            tg(f"Telegram oldest chats: stopped at {deleted} deleted", f"{failed} could not be deleted (groups, channels or errors).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
