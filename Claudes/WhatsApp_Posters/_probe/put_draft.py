"""Put the full message into ONE chat as a DRAFT (user 2026-12-25). Never presses Send.
Clears an old partial draft first, types the right template key by key, checks it, leaves it in the box.
Marks the number 'draft_left' so the script never retries it.
python3 _probe/put_draft.py 9478613159"""
import random, re, sqlite3, sys, time
sys.path.insert(0, ".")
import send_posters as S

ph = sys.argv[1]
con = S.db()
name, college = con.execute("select name, college from sent where phone=? order by id desc limit 1", (ph,)).fetchone()
text, tpl = S.message_for({"name": name, "college": college})
print("template:", tpl, "| greeting:", next(l for l in text.splitlines() if l.startswith("Dear")))
d = S.open_edge()
try:
    S.wait_ready(d); print("open:", S.open_chat(d, ph) or "ok"); S.pause(6, 10)
    box = S.find(d, ['footer div[contenteditable="true"]'], 20)
    S.edge_to_front(d); S.safe_click(d, box); S.pause(0.6, 1.2)
    if S.norm(box.get_attribute("innerText") or ""):
        print("old draft chars:", len(S.norm(box.get_attribute("innerText"))), "-> cleared:", S.cdp_clear(d, box))
    for i, line in enumerate(text.split("\n")):
        d.execute_cdp_cmd("Page.bringToFront", {}); d.execute_script("arguments[0].focus();", box)
        for ch in line:
            S.cdp_type_char(d, ch); time.sleep(random.uniform(0.06, 0.14))
        if i < len(text.split("\n")) - 1:
            S.cdp_newline(d); time.sleep(random.uniform(0.15, 0.35))
    S.pause(3, 6)
    sq = lambda x: re.sub(r"[\s\u200b\u200c\u200d\ufeff\u00a0]+", "", x or "")
    typed = S.norm(box.get_attribute("innerText") or "")
    print(f"draft typed: {len(typed)}/{len(S.norm(text))} chars, complete: {sq(typed) == sq(text)}")
    S.shot(d, "draft_put")
    S.pause(4, 8)                      # let WhatsApp store the draft before the chat is left
    S.browse_chat_list(d); S.pause(3, 5)
finally:
    S.close_edge(d)
con.execute("update sent set status='draft_left', detail=detail || ' - full draft put in the chat for a manual send (user 25 Dec)'"
            " where id=(select max(id) from sent where phone=?)", (ph,))
con.commit()
print("marked draft_left")
