"""Delete Telegram chats that contain nothing but "<name> joined Telegram" (user 2026-12-13/14).
Telegram makes a chat + alert whenever a phone contact joins; Sandeep does not know most of them. This script uses
Telegram Web (web.telegram.org/k) in this project's own Firefox (profile firefox_profile/, Marionette 2834, logged in
once by QR). A chat is deleted ONLY when its last message is the "joined Telegram" notice AND, opened, it holds no
other message (no real conversation is ever deleted). Delete = "Delete" -> "Delete for me" (only on this account).
Human pace: 8-15 s between deletions, 6-15 s page pauses; one Firefox, one tab.
    python3 cleanup_joined.py --dry-run          # list the matching chats, delete nothing
    python3 cleanup_joined.py --max 5            # delete at most 5 (test)
    python3 cleanup_joined.py --hard-stop-minutes 5   # scheduled: stop after 5 min
    python3 cleanup_joined.py --deleted-accounts      # every chat named "Deleted Account" (2026-12-18)
"""
from __future__ import annotations
import random
import re
import sys
import time
from pathlib import Path
sys.path.insert(0, "/Volumes/Seagate/Claudes/scripts")
import ig_mac_firefox as F  # noqa: E402  (shared Firefox / Marionette helpers)
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
HERE = Path(__file__).resolve().parent
PROFILE = str(HERE / "firefox_profile")
PORT = 2834
# 2026-12-19 user: a second, parallel browser: --profile firefox_profile_2 --port 2835
if "--profile" in sys.argv:
    PROFILE = str(HERE / sys.argv[sys.argv.index("--profile") + 1])
if "--port" in sys.argv:
    PORT = int(sys.argv[sys.argv.index("--port") + 1])
URL = "https://web.telegram.org/k/"
JOINED = re.compile(r"\bjoined Telegram\b", re.I)
DRY = "--dry-run" in sys.argv
# 2026-12-18 user: --deleted-accounts = delete every chat NAMED "Deleted Account" (the person deleted Telegram),
# whatever it holds; the joined-chat rule is not used in this mode.
DELETED_MODE = "--deleted-accounts" in sys.argv
# 2026-12-19 user: --unanswered = PRIVATE chats where only the other person wrote (1-5 messages) and Sandeep never
# replied. Groups / channels (negative peer id) and these names are never touched.
UNANSWERED_MODE = "--unanswered" in sys.argv
MAX_THEIR = 5
KEPT_FILE = HERE / "logs" / "unanswered_kept.txt"     # peers already checked and kept: not opened again
KEPT_PEERS = set(KEPT_FILE.read_text().split()) if UNANSWERED_MODE and KEPT_FILE.exists() else set()
KEEP_NAMES = re.compile(r"^(saved messages|archived chats|telegram|botfather|sandeepmacbookalerts|replies)$", re.I)
DELETED_RE = re.compile(r"^deleted account$", re.I)
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 0
STOP_AT = (time.time() + float(sys.argv[sys.argv.index("--hard-stop-minutes") + 1]) * 60
           if "--hard-stop-minutes" in sys.argv else 0)
LOG = HERE / "logs" / f"cleanup_{time.strftime('%Y%m%d_%H%M%S')}.log"
def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
CHATS_JS = r"""
const out = [];
document.querySelectorAll('[data-sj]').forEach(e => e.removeAttribute('data-sj'));   // 2026-12-18: no stale marks
// 2026-12-18: skip the search panel - a leftover search ("Private Chat") showed 15 results instead of the chat list
[...document.querySelectorAll('.chatlist a.chatlist-chat, .chatlist .chatlist-chat')]
  .filter(e => !e.closest('.sidebar-search, .search-super') && e.getClientRects().length)   // visible folder only
  .forEach((e, i) => {
  const title = (e.querySelector('.peer-title, .row-title, .user-title') || {}).innerText || '';
  const sub = (e.querySelector('.row-subtitle, .dialog-subtitle, .user-last-message') || {}).innerText || '';
  const unread = (e.querySelector('.badge, .dialog-subtitle-badge') || {}).innerText || '';
  e.setAttribute('data-sj', String(i));
  const pinned = !!e.querySelector('.is-pinned, [class*=pinned]');
  out.push({i, peer: e.getAttribute('data-peer-id') || '', title: title.trim(), sub: sub.trim(), unread: unread.trim(), pinned});
});
return out;
"""
SCROLL_JS = r"""
const it = [...document.querySelectorAll('.chatlist .chatlist-chat')].filter(e => e.getClientRects().length && !e.closest('.sidebar-search'));
let p = it.length ? it[it.length - 1].parentElement : null;
while (p && !(p.scrollHeight > p.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
if (!p) return false;
const before = p.scrollTop;
if (arguments[0] === 0) p.scrollTop = 0; else p.scrollTop = before + p.clientHeight * 0.8;
return Math.abs(p.scrollTop - before) > 5;
"""
def dismiss_tips(d) -> bool:
    """2026-12-18: Telegram Web now shows a full-screen 'tips' overlay (Appearance, Next Tip) when a chat is opened;
    it covers the chat, so no chat seemed to open. Close it with its X (real click)."""
    if not d.execute_script("return [...document.querySelectorAll('button, .btn')].some(b => b.getClientRects().length &&"
                            " /Next Tip|Previous Tip/.test(b.innerText || ''));"):
        return False
    xs = [b for b in d.find_elements(By.CSS_SELECTOR, "button.close[class*='_closeButton']") if b.is_displayed()]
    time.sleep(random.uniform(0.6, 1.8))
    if xs:
        ActionChains(d).move_to_element(xs[0]).click().perform()
    else:
        ActionChains(d).send_keys("\ue00c").perform()
    time.sleep(1.5)
    return True
def chats(d) -> list[dict]:
    return d.execute_script(CHATS_JS) or []
def unanswered_inside(d) -> str:
    """With a private chat open: 'delete' when the other person wrote 1-5 messages and there is no message from
    Sandeep; otherwise the reason it is kept. Bots (with a bot keyboard / 'bot' in the status) are kept."""
    time.sleep(1.5)
    info = d.execute_script(r"""
      const b = [...document.querySelectorAll('.bubbles .bubble')].filter(x => x.getClientRects().length &&
                 !x.classList.contains('service') && !x.classList.contains('is-date'));
      const st = [...document.querySelectorAll('.topbar .info, .topbar .chat-info .info')]
                 .filter(e => e.getClientRects().length).map(e => e.innerText).join(' ');
      return {out: b.filter(x => x.classList.contains('is-out')).length,
              inc: b.filter(x => x.classList.contains('is-in')).length, status: st};""")
    if re.search(r"\bbot\b", info.get("status", ""), re.I):
        return "bot"
    if info["out"]:
        return f"you replied ({info['out']} of yours)"
    if info["inc"] == 0:
        return "no messages"
    if info["inc"] > MAX_THEIR:
        return f"{info['inc']} messages from them"
    return "delete"


def only_joined_inside(d) -> bool:
    """With the chat open: True when every bubble is the service notice (no real message)."""
    time.sleep(3)
    info = d.execute_script(r"""
      const b = [...document.querySelectorAll('.bubbles .bubble')].filter(x => x.getClientRects().length);
      const real = b.filter(x => !x.classList.contains('service') && !x.classList.contains('is-date'));
      const svc = b.filter(x => x.classList.contains('service')).map(x => x.innerText.trim());
      return {real: real.length, svc};""")
    # a "joined" chat shows only the "No messages here yet..." placeholder (the notice is not a message inside)
    return info["real"] == 0
def delete_open_chat(d) -> bool:
    """Chat header menu -> Delete -> confirm 'Delete' (for me)."""
    def click_text(rx, scope="body"):
        return d.execute_script(r"""
          const rx = new RegExp(arguments[0], 'i');
          const el = [...document.querySelectorAll(arguments[1] + ' .btn-menu-item, ' + arguments[1] + ' button, ' +
                       arguments[1] + ' .popup-button')].filter(x => x.getClientRects().length)
                     .find(x => rx.test(((x.innerText || '').trim() || x.textContent || '').replace(/[\ue000-\uf8ff]/g, '').trim()));
          if (!el) return '';
          el.click(); return ((el.innerText || '').trim() || el.textContent || 'x').replace(/[\ue000-\uf8ff]/g, '').trim() || 'x';""", rx, scope)
    menu = d.find_elements(By.CSS_SELECTOR, ".topbar .chat-utils .btn-menu-toggle, .chat-utils .btn-menu-toggle, "
                                            ".topbar.has-avatar .btn-menu-toggle")   # 2026-12-18 new header
    menu = [m for m in menu if m.is_displayed()]
    top = [m for m in d.find_elements(By.CSS_SELECTOR, ".topbar .btn-menu-toggle") if m.is_displayed()]
    menu = top or menu               # 2026-12-18: the open chat's own menu (other toggles exist on the page)
    if not menu:
        log("  no chat menu button"); return False
    time.sleep(random.uniform(0.6, 1.8)); d.execute_script("arguments[0].click();", menu[-1]); time.sleep(1.2)
    if not click_text(r"^Delete( chat)?$"):
        log("  no 'Delete' in the chat menu"); return False
    time.sleep(1.5)
    got = click_text(r"^Delete( chat| for me)?$", ".popup")
    time.sleep(2)
    return bool(got)
def main() -> int:
    if not F.launch_profile(PROFILE, PORT, url=URL, wait_seconds=60):
        log("Firefox did not start"); return 2
    d = F.attach(PORT)
    if not d:
        log("could not attach to Firefox"); return 2
    d.get(URL)               # 2026-12-18: always a fresh page - a stale one kept a stuck "tips" overlay, no chat opened
    time.sleep(random.uniform(6, 10))
    # 2026-12-18: close a search left open (then only search results are visible, not the chat list)
    for _ in range(3):
        if not d.execute_script("return !!document.querySelector('.sidebar-search.active');"):
            break
        back = [b for b in d.find_elements(By.CSS_SELECTOR, ".sidebar-header .sidebar-back-button") if b.is_displayed()]
        if back:                                   # a JS click does not close it; a real mouse click does
            time.sleep(random.uniform(0.6, 1.8))
            ActionChains(d).move_to_element(back[0]).click().perform()
        else:
            ActionChains(d).send_keys("\ue00c").perform()
        time.sleep(random.uniform(2, 3))
    # 2026-12-18: every folder has its own chat list in the page; work in "All" (another folder was showing)
    tabs = [t for t in d.find_elements(By.CSS_SELECTOR, ".menu-horizontal-div-item")
            if t.is_displayed() and (t.get_attribute("innerText") or "").strip().lower().startswith("all")]
    if tabs:
        time.sleep(random.uniform(0.6, 1.8))
        ActionChains(d).move_to_element(tabs[0]).click().perform()
        time.sleep(random.uniform(3, 5))
    if not chats(d):
        log("chat list not visible - logged in? (scan the QR once in this Firefox)"); return 3
    d.execute_script(SCROLL_JS, 0)                 # start at the top of the list (newest chats)
    time.sleep(random.uniform(3, 5))
    log(f"{'DRY RUN' if DRY else 'LIVE'}: looking for " + ("unanswered private chats (1-5 from them, none from you)" if UNANSWERED_MODE else "chats named 'Deleted Account'" if DELETED_MODE else
        "'joined Telegram' chats") + f" (max {MAX or 'all'})")
    seen, deleted, matched, idle = set(), 0, 0, 0
    open_fail = 0
    while idle < 4:          # 2026-12-18: 4 steps without new chats and without moving = end of the list
        if STOP_AT and time.time() > STOP_AT:
            log("hard stop: time limit reached"); break
        if MAX and (deleted if not DRY else matched) >= MAX:
            break
        hit = None
        if not chats(d):     # 2026-12-18: an open chat hides the list in this window size - close it (Escape)
            ActionChains(d).send_keys("\ue00c").perform(); time.sleep(random.uniform(2, 3))
        for c in chats(d):
            key = c["peer"] or c["title"]
            if key in seen:
                continue
            if UNANSWERED_MODE:
                is_private = c["peer"] and not c["peer"].startswith("-")
                if is_private and not KEEP_NAMES.match(c["title"]) and not c.get("pinned") and c["peer"] not in KEPT_PEERS:
                    hit = c; break
            elif (DELETED_RE.match(c["title"]) if DELETED_MODE else JOINED.search(c["sub"])):
                hit = c; break
            seen.add(key)
        if not hit:
            # scroll the chat list for older chats
            before = len(seen)
            # 2026-12-18: the chat list is virtual (~1300 chats, ~148,000 px; only ~15 rows exist at a time).
            # Jumping to the end skipped every chat in between - step down one screen at a time instead.
            moved = d.execute_script(SCROLL_JS, 1)
            time.sleep(random.uniform(3, 5))
            fresh = [c for c in chats(d) if (c["peer"] or c["title"]) not in seen]
            idle = 0 if (fresh or moved) else idle + 1
            continue
        seen.add(hit["peer"] or hit["title"])
        matched += 1
        if DRY and not UNANSWERED_MODE:
            log(f"  would delete: {hit['title'][:40]} | {hit['sub'][:60]}")
            continue
        el = [e for e in d.find_elements(By.CSS_SELECTOR, f"[data-sj='{hit['i']}']") if e.is_displayed()]
        if not el:
            continue
        # 2026-12-18: no Escape here any more - it left Telegram Web ignoring the next click (chat did not open)
        time.sleep(random.uniform(0.6, 1.8))
        opened = False
        for how in ("hash", "mouse", "js"):
            try:
                if how == "hash":            # 2026-12-18: clicks were often ignored; Telegram Web opens a chat at #<peer id>
                    if not hit["peer"]:
                        continue
                    d.execute_script("location.hash = arguments[0];", "#" + hit["peer"])
                elif how == "mouse":
                    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", el[0]); time.sleep(0.5)
                    ActionChains(d).move_to_element(el[0]).click().perform()
                else:
                    d.execute_script("arguments[0].click();", el[0])
            except Exception:
                pass
            # 2026-12-18: a chat now takes 3-5 s to open; the "tips" overlay goes away by itself when it does
            # (its X closes the chat, so it is not clicked). Poll the visible header for up to 10 s.
            head = ""
            for _w in range(10):
                time.sleep(1)
                head = d.execute_script("const h = [...document.querySelectorAll('.topbar .chat-info .peer-title, .topbar .peer-title')]"
                                        ".find(e => e.getClientRects().length);"
                                        "return h ? h.innerText.trim() : '';") or ""
                if head and head[:20].lower() == hit["title"][:20].lower():
                    break
            if head and head[:20].lower() == hit["title"][:20].lower():
                opened = True; break
        if not opened:   # safety: never check / delete when the right chat is not open
            log(f"  could not open the chat - skipped: {hit['title'][:40]} (header shows {head[:40]!r}, "
                f"{len(el)} element(s), url {d.current_url[-30:]})")
            open_fail += 1
            if not (HERE / "logs" / "open_fail.png").exists():
                d.save_screenshot(str(HERE / "logs" / "open_fail.png"))
            if open_fail >= 2:   # 2026-12-18: Telegram Web got stuck (empty list + tips overlay) - reload once
                log("  2 chats in a row did not open - reloading Telegram Web")
                seen.discard(hit["peer"] or hit["title"]); matched -= 1
                d.get(URL); time.sleep(random.uniform(8, 12)); open_fail = 0
                d.execute_script(SCROLL_JS, 0); time.sleep(random.uniform(3, 5))
            ActionChains(d).send_keys("\ue00c").perform(); time.sleep(2); continue
        if UNANSWERED_MODE:
            verdict = unanswered_inside(d)
            if verdict != "delete":
                log(f"  KEPT ({verdict}): {hit['title'][:40]}")
                matched -= 1
                if hit["peer"]:
                    KEPT_PEERS.add(hit["peer"])
                    with open(KEPT_FILE, "a") as kf:
                        kf.write(hit["peer"] + "\n")
                ActionChains(d).send_keys("\ue00c").perform(); time.sleep(1); continue
            if DRY:
                log(f"  would delete (unanswered): {hit['title'][:40]} | {hit['sub'][:50]}")
                ActionChains(d).send_keys("\ue00c").perform(); time.sleep(1); continue
        elif not DELETED_MODE and not only_joined_inside(d):
            log(f"  KEPT (has real messages): {hit['title'][:40]}")
            ActionChains(d).send_keys("\ue00c").perform(); time.sleep(2); continue
        open_fail = 0
        if delete_open_chat(d):
            deleted += 1
            log(f"  [deleted #{deleted}] {hit['title'][:40]} | {hit['sub'][:50]}")
            time.sleep(random.uniform(1.5, 3) if UNANSWERED_MODE else random.uniform(8, 15))
        else:
            log(f"  delete failed: {hit['title'][:40]}")
            ActionChains(d).send_keys("\ue00c").perform()   # Escape
            time.sleep(2)
    log(f"DONE: {'would delete' if DRY else 'deleted'} {matched if DRY else deleted} chat(s); "
        f"{len(seen) - matched} other chat(s) looked at and left untouched")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
