"""Probe 2026-12-25: find a way to clear an old unsent draft in a chat. SENDS NOTHING.
python3 _probe_clear_draft.py 7909053541"""
import sys, time
import sys as _s; _s.path.insert(0, ".."); import send_posters as S

phone = sys.argv[1]
d = S.open_edge()
try:
    print("ready:", S.wait_ready(d))
    print("open chat:", S.open_chat(d, phone) or "ok")
    box = S.find(d, ['footer div[contenteditable="true"]'], 20)
    L = lambda: len(S.norm(box.get_attribute("innerText") or ""))
    print("draft chars at start:", L())
    S.edge_to_front(d); S.safe_click(d, box); time.sleep(0.8)
    tries = [
        ("CmdA(selectAll) + Backspace(deleteBackward)", lambda: (S.cdp_key(d, "a", "KeyA", 65, modifiers=4, commands=["selectAll"]), time.sleep(0.4),
                                                               S.cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"]))),
        ("CmdA(selectAll) + insertText(' ') + Backspace", lambda: (S.cdp_key(d, "a", "KeyA", 65, modifiers=4, commands=["selectAll"]), time.sleep(0.4),
                                                                 d.execute_cdp_cmd("Input.insertText", {"text": " "}), time.sleep(0.4),
                                                                 S.cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"]))),
        ("Cmd+Shift+Up/Down select + Backspace", lambda: (S.cdp_key(d, "ArrowDown", "ArrowDown", 40, modifiers=4, commands=["moveToEndOfDocument"]), time.sleep(0.3),
                                                         S.cdp_key(d, "ArrowUp", "ArrowUp", 38, modifiers=12, commands=["moveToBeginningOfDocumentAndModifySelection"]), time.sleep(0.4),
                                                         S.cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"]))),
    ]
    for name, fn in tries:
        if L() == 0:
            break
        fn(); time.sleep(1.2)
        print(f"{name}: {L()} chars left")
    if L():
        S.cdp_key(d, "ArrowDown", "ArrowDown", 40, modifiers=4, commands=["moveToEndOfDocument"])
        for i in range(60):                        # word by word from the end (Option+Backspace)
            S.cdp_key(d, "Backspace", "Backspace", 8, modifiers=1, commands=["deleteWordBackward"]); time.sleep(0.12)
        time.sleep(1); print("60 x Option+Backspace:", L(), "chars left")
    S.shot(d, "probe_clear_end")
finally:
    S.close_edge(d)
