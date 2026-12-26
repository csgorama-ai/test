import sys, time
import sys as _s; _s.path.insert(0, ".."); import send_posters as S
d = S.open_edge()
try:
    S.wait_ready(d); print("open:", S.open_chat(d, sys.argv[1]) or "ok")
    boxes = d.find_elements("css selector", 'footer div[contenteditable="true"]')
    print("boxes:", len(boxes), [ (b.get_attribute("data-tab"), b.get_attribute("aria-label"), len(b.get_attribute("innerText") or "")) for b in boxes])
    box = boxes[-1]
    S.edge_to_front(d); S.safe_click(d, box); time.sleep(0.8)
    print("active:", d.execute_script("const a=document.activeElement; return [a.tagName, a.getAttribute('contenteditable'), a.getAttribute('aria-label'), a===arguments[0], arguments[0].contains(a)]", box))
    d.execute_script("const b=arguments[0]; b.focus(); const r=document.createRange(); r.selectNodeContents(b); r.collapse(false); const s=getSelection(); s.removeAllRanges(); s.addRange(r);", box)
    time.sleep(0.4); d.execute_cdp_cmd("Input.insertText", {"text": "Z"}); time.sleep(0.8)
    print("after insert Z:", len(box.get_attribute("innerText") or ""))
    d.execute_script("const b=arguments[0]; b.focus(); const r=document.createRange(); r.selectNodeContents(b); const s=getSelection(); s.removeAllRanges(); s.addRange(r);", box)
    time.sleep(0.4); S.cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"]); time.sleep(1)
    print("after JS-select + Backspace:", len(S.norm(box.get_attribute("innerText") or "")))
    S.shot(d, "probe_focus_end")
finally:
    S.close_edge(d)
