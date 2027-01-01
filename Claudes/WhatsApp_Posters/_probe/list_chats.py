"""Read-only probe (2026-12-31): open WhatsApp Web, scroll the main chat list (not Archived) slowly, save the rows
to logs/chat_list_<time>.json and a screenshot. Sends nothing."""
import json, sys, time, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import send_posters as sp

ROWS_JS = r"""
const pane = document.querySelector('#pane-side') || document.querySelector('[aria-label="Chat list"]');
if (!pane) return {err: 'no chat list'};
const rows = [...pane.querySelectorAll('[role="listitem"], [role="row"]')];
return {top: pane.scrollTop, h: pane.scrollHeight, ch: pane.clientHeight,
  rows: rows.map(r => {
    const t = r.querySelector('span[title]');
    return {title: t ? t.getAttribute('title') : '', text: (r.innerText || '').slice(0, 160),
            group: !!r.querySelector('[data-icon*="group" i], [data-icon="default-group"]'),
            y: Math.round(r.getBoundingClientRect().top)};
  })};"""

d = sp.open_edge()
print("ready:", sp.wait_ready(d, 90))
print("popups:", sp.handle_popups(d, "probe"))
time.sleep(3)
seen, order, stuck = {}, [], 0
d.execute_script("const p=document.querySelector('#pane-side'); if(p) p.scrollTo(0,0);")
time.sleep(3)
first = d.execute_script(ROWS_JS)
sp.shot(d, "probe_chatlist")
while stuck < 4:
    r = d.execute_script(ROWS_JS)
    if r.get("err"):
        print(r); break
    new = 0
    for x in sorted(r["rows"], key=lambda z: z["y"]):
        k = x["title"] or x["text"][:40]
        if k and k not in seen:
            seen[k] = x; order.append(k); new += 1
    stuck = 0 if new else stuck + 1
    d.execute_script("const p=document.querySelector('#pane-side'); if(p) p.scrollBy(0, p.clientHeight*0.8);")
    time.sleep(random.uniform(2, 4))
out = sp.HERE / "logs" / f"chat_list_{time.strftime('%Y%m%d_%H%M')}.json"
out.write_text(json.dumps({"first_screen": first, "chats": [seen[k] for k in order]}, indent=1, ensure_ascii=False))
print("chats:", len(order), "->", out)
d.execute_script("const p=document.querySelector('#pane-side'); if(p) p.scrollTo(0,0);")
