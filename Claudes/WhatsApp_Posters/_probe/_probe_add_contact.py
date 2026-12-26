"""Probe 2026-12-25: what does WhatsApp Web offer to save an unsaved number as a contact? SAVES NOTHING, SENDS NOTHING.
python3 _probe/_probe_add_contact.py 7909053541"""
import sys, time, json
sys.path.insert(0, ".")
import send_posters as S

BTN_JS = """return [...document.querySelectorAll('button,[role=button],[role=menuitem],li,div[aria-label],span[data-icon]')]
  .filter(e => (e.offsetWidth || e.offsetHeight))
  .map(e => ((e.innerText || '').trim().split('\\n')[0] || e.getAttribute('aria-label') || e.getAttribute('data-icon') || '').slice(0, 60))
  .filter(t => /contact|add|save|name|edit|new/i.test(t)).slice(0, 40);"""
FORM_JS = """return [...document.querySelectorAll('input,[contenteditable=true],[role=switch],input[type=checkbox]')]
  .filter(e => (e.offsetWidth || e.offsetHeight))
  .map(e => [e.tagName, e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.getAttribute('title') || '', e.getAttribute('type') || '', e.getAttribute('aria-checked') || e.checked]);"""

d = S.open_edge()
try:
    S.wait_ready(d); print("open:", S.open_chat(d, sys.argv[1]) or "ok"); S.pause(6, 10)
    print("chat screen:", json.dumps(d.execute_script(BTN_JS), ensure_ascii=False))
    S.shot(d, "probe_contact_1_chat")
    hdr = S.find(d, ['#main header [title]', '#main header span[dir=auto]', '#main header'], 10)   # open contact info
    S.safe_click(d, hdr); S.pause(6, 10)
    print("contact info:", json.dumps(d.execute_script(BTN_JS), ensure_ascii=False))
    S.shot(d, "probe_contact_2_info")
    clicked = d.execute_script("""const b=[...document.querySelectorAll('button,[role=button],div[tabindex]')].filter(e=>(e.offsetWidth||e.offsetHeight)
        && /^(add|add( to)? contacts?|save contact|add contact)$/i.test((e.innerText||e.getAttribute('aria-label')||'').trim()))[0];
        if (b) { b.click(); return (b.innerText||b.getAttribute('aria-label')).trim(); } return '';""")
    print("clicked:", clicked or "(no Add contact button)")
    if clicked:
        S.pause(5, 8)
        print("form fields:", json.dumps(d.execute_script(FORM_JS), ensure_ascii=False))
        print("form buttons:", json.dumps(d.execute_script(BTN_JS), ensure_ascii=False))
        S.shot(d, "probe_contact_3_form")
finally:
    S.close_edge(d)       # closing without saving
