#!/usr/bin/env python3
"""New Year 2027 poster to every chat in the main WhatsApp chat list (not Archived) - user 2026-12-31.

Poster: ~/Downloads/NewYear2027_PlacementHub_Sunrise_A_with_names.png, as an HD photo, no caption.
Chats: the list saved by _probe/list_chats.py (logs/chat_list_*.json, newest), minus SKIP. Each chat at most once
(data/newyear_2027.db); a new run continues with the rest.
Per chat: scroll the chat list to its row, click it, check the chat header shows that name, Attach -> Photos &
videos -> the poster, HD, check the caption box is EMPTY (a saved draft would become the caption -> skipped),
Send, wait for the sent mark. 90-150 s between chats (human speed). Stops on: logged out, an unknown pop-up,
2 failures in a row. Telegram at the start and the end.

    python3 send_newyear_poster.py [--max N] [--dry-run]
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import send_posters as sp

# 2026-12-31: the 1080x1080 original gave "Can't set to HD - This media isn't HD resolution" (same as the 22 Dec
# GPT Guru fix): send a 3240x3240 copy (sips -z) so WhatsApp accepts HD.
POSTER = sp.HERE / "posters" / "NewYear2027_PlacementHub_Sunrise_A_with_names_hires_3240.png"
DB = sp.HERE / "data" / "newyear_2027.db"
TEST_CHAT = "Sandeep"                      # own chat: first send = live check that it arrives as a PHOTO
GAP = (90, 150)
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10 ** 6
DRY = "--dry-run" in sys.argv

FIND_ROW_JS = r"""
const want = arguments[0];
const pane = document.querySelector('#pane-side');
if (!pane) return {err: 'no chat list'};
const rows = [...pane.querySelectorAll('[role="listitem"], [role="row"]')];
const r = rows.find(x => { const t = x.querySelector('span[title]'); return t && t.getAttribute('title') === want; });
return {row: r || null, top: pane.scrollTop, max: pane.scrollHeight - pane.clientHeight};"""

HEADER_JS = r"""
const h = document.querySelector('#main header');
return h ? (h.innerText || '') : '';"""

DRAFT_JS = r"""
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const c = [...document.querySelectorAll('footer div[contenteditable="true"]')].filter(vis)[0];
return c ? (c.innerText || '').replace(/\u200b/g, '').trim() : '';"""

CAPTION_JS = r"""
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const c = [...document.querySelectorAll('div[contenteditable="true"]')].filter(vis)
  .find(e => /caption/i.test(e.getAttribute('aria-label') || '') || e.closest('[role="dialog"]'));
return c ? (c.innerText || '').replace(/\u200b/g, '').trim() : null;"""


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("create table if not exists sent (title text primary key, at text, status text, detail text)")
    c.commit()
    return c


def chats() -> list[str]:
    files = sorted((sp.HERE / "logs").glob("chat_list_*.json"))
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    return [c["title"] for c in data["chats"] if c["title"] and c["title"] != TEST_CHAT]


def open_chat(d, title: str) -> bool:
    d.execute_script("document.querySelector('#pane-side').scrollTo(0, 0);")
    sp.pause(1.5, 3)
    for _ in range(40):
        r = d.execute_script(FIND_ROW_JS, title)
        if r.get("err"):
            return False
        if r.get("row"):
            d.execute_script("arguments[0].scrollIntoView({block: 'center'});", r["row"])
            sp.pause(0.6, 1.8)
            sp.safe_click(d, r["row"])
            sp.pause(3, 6)
            return title.split(" (")[0][:25].lower() in sp.norm(d.execute_script(HEADER_JS)).lower()
        if r["top"] >= r["max"] - 2:
            return False
        d.execute_script("const p=document.querySelector('#pane-side'); p.scrollBy(0, p.clientHeight*0.7);")
        sp.pause(1.5, 3)
    return False


CLOSE_JS = r"""
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const b = [...document.querySelectorAll('[aria-label="Close"], [aria-label="Cancel"], span[data-icon="x"], span[data-icon="close"]')]
  .filter(vis).map(e => e.closest('button, div[role="button"]') || e)[0];
if (b) { b.click(); return true; } return false;"""


def close_preview(d) -> bool:
    """Close the photo preview without sending. True = the preview is gone."""
    for _ in range(3):
        if not d.find_elements("css selector", '[aria-label="Send 1 selected"]'):
            return True
        if not d.execute_script(CLOSE_JS):
            sp.edge_to_front(d)
            sp.cdp_key(d, "Escape", "Escape", 27)
        sp.pause(1.5, 2.5)
    return not d.find_elements("css selector", '[aria-label="Send 1 selected"]')


def send_to(d, title: str) -> tuple[str, str]:
    if not open_chat(d, title):
        return "failed", "the chat row was not found / did not open"
    p = sp.handle_popups(d, "chat opened")
    if p:
        return "unknown_popup", p
    if not sp.wait_stable_chat(d, 60):
        return "failed", "the chat did not finish loading"
    sp.pause(2, 4)
    draft = d.execute_script(DRAFT_JS)
    if draft:
        return "skipped_draft", f"the message box holds a saved draft ('{draft[:60]}') - it would become the caption; not sent"
    attach = sp.find(d, ['footer button[aria-label="Attach"]', 'button[aria-label="Attach"]', '[aria-label="Attach"]',
                         '[title="Attach"]', 'span[data-icon="plus-rounded"]', 'span[data-icon="attach-menu-plus"]',
                         'span[data-icon="clip"]', 'span[data-icon="attach"]'], 30)
    if not attach:
        return "failed", "no Attach button"
    before = sp.out_count(d)
    sp.pause(0.6, 1.8); sp.safe_click(d, attach); sp.pause(1.5, 3)
    err = sp.upload_as_photo(POSTER)
    if err:
        sp.shot(d, "ny_upload_failed")
        return "failed", err
    sp.pause(4, 7)
    if not sp.find(d, ['[aria-label="Send 1 selected"]', '[aria-label^="Send"][role="button"]'], 20):
        sp.shot(d, "ny_no_preview")
        return "failed", "the photo preview did not open"
    cap = d.execute_script(CAPTION_JS)
    if cap:
        sp.shot(d, "ny_caption_not_empty")
        return "unknown_popup", f"the caption box had text ('{cap[:60]}') - NOT sent; run stopped (Edge closes, preview discarded)"
    if DRY:
        sp.shot(d, "ny_dry_preview")
        return "unknown_popup", "DRY RUN: preview OK, not sent (run stops here, Edge closes)", "preview OK, not sent"
    hd = sp.choose_hd(d)                                  # HD first, then check WhatsApp accepted it
    sp.pause(1, 2)
    dl = " | ".join(d.execute_script(sp.STATE_JS)["dialogs"])
    if re.search(r"can.t set to hd|isn.t hd", dl, re.I):   # user 31 Dec: harmless, it still arrives as a photo
        sp.pause(0.6, 1.8)
        d.execute_script(sp.CLICK_JS, r"^ok$", r"can.t set to hd|isn.t hd")
        sp.pause(1.5, 2.5)
        hd += " - WhatsApp said 'Can't set to HD', OK pressed (standard quality)"
    orig = sp.choose_hd
    sp.choose_hd = lambda _d: hd                           # already chosen - press_send must not toggle it back
    try:
        return sp.press_send(d, before)
    finally:
        sp.choose_hd = orig


def main() -> int:
    if not POSTER.exists():
        print(f"poster missing: {POSTER}"); return 1
    con = db()
    done = {r[0] for r in con.execute("select title from sent where status in ('sent', 'skipped_draft', 'uncertain')")}
    todo = [t for t in chats() if t not in done][:MAX]
    if TEST_CHAT not in done and not DRY:
        todo = [TEST_CHAT] + todo
    sp.log(f"New Year poster: {len(todo)} chat(s) to send{' (DRY RUN)' if DRY else ''}")
    if not todo:
        return 0
    if not DRY:
        sp.telegram("WhatsApp New Year poster: started",
                    f"Sending the PlacementHub New Year 2027 poster (HD photo, no caption) to {len(todo)} chats in the "
                    f"main chat list, {GAP[0]}-{GAP[1]} s apart (about {len(todo) * 2.3:.0f} min).")
    d = sp.open_edge()
    r = sp.wait_ready(d, 90)
    if r != "ok":
        sp.telegram("WhatsApp New Year poster: NOT started", f"WhatsApp Web is not ready ({r})."); return 1
    p = sp.handle_popups(d, "start")
    if p:
        sp.telegram("WhatsApp New Year poster: NOT started", f"Unknown pop-up: {p}"); return 1
    counts: dict[str, int] = {}
    bad, stop = 0, ""
    try:
        for i, title in enumerate(todo, 1):
            sp.log(f"[{i}/{len(todo)}] {title}")
            sp.COMMIT["poster"] = False
            try:
                status, detail = send_to(d, title)
            except Exception as e:  # noqa: BLE001
                status, detail = "failed", f"error: {str(e).splitlines()[0][:120]}"
            if status == "failed" and sp.COMMIT["poster"]:
                status = "uncertain"                      # Send was pressed: never send again automatically
            sp.log(f"   {status}: {detail}")
            counts[status] = counts.get(status, 0) + 1
            if not DRY:
                con.execute("insert or replace into sent values (?,?,?,?)",
                            (title, dt.datetime.now().isoformat(timespec="seconds"), status, detail))
                con.commit()
            if "STICKER" in detail.upper():
                stop = "it went out as a STICKER - stopped at once"; break
            if title == TEST_CHAT and not (status == "sent" and detail.endswith("; photo")):
                stop = f"the test send to your own chat was not confirmed as a photo ({status}: {detail})"; break
            if status in ("logged_out", "unknown_popup"):
                stop = f"{status}: {detail}"; break
            bad = bad + 1 if status == "failed" else 0
            if bad >= 2:
                stop = "two failures in a row"; break
            if i < len(todo):
                if status in ("sent", "uncertain"):
                    sp.pause(*GAP)
                else:
                    sp.pause(15, 30)
    finally:
        summary = ", ".join(f"{v} {k}" for k, v in counts.items()) or "nothing"
        left = len([t for t in chats() if t not in {r[0] for r in con.execute(
            "select title from sent where status in ('sent', 'skipped_draft', 'uncertain')")}])
        sp.log(f"DONE: {summary}. {left} left." + (f" STOP: {stop}" if stop else ""))
        if not DRY:
            s = sp.shot(d, "ny_end")
            sp.telegram("WhatsApp New Year poster: " + ("STOPPED" if stop else "done"),
                        f"{summary}. {left} chat(s) left." + (f"\nReason: {stop}" if stop else ""), s if stop else None)
        try:
            sp.close_edge(d)
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
