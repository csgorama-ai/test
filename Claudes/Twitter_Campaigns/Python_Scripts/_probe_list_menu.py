"""Read-only probe (2027-01-01): open one investor profile, open the '...' menu of their first own post, record the
menu items + a screenshot, close it with Escape. Nothing is clicked in the menu."""
import json, os, sqlite3, sys, time, random
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import like_founders as lf
import x_poster

OUT = os.path.join(lf.LOGS_DIR, "probe_list_menu.json")
con = sqlite3.connect(os.path.join(lf.ROOT_DIR, "Database", "x_investors.db"))
handle = con.execute("select handle from accounts where is_investor='yes' and follow_result='FOLLOWED' order by seen desc limit 1").fetchone()[0]

FIRST_POST_MORE_JS = r"""
const want = arguments[0].toLowerCase();
const arts = [...document.querySelectorAll('article')];
for (const a of arts) {
  const own = [...a.querySelectorAll('a[href]')].some(x => (x.getAttribute('href') || '').toLowerCase() === '/' + want);
  const repost = /reposted/i.test((a.innerText || '').slice(0, 120));
  if (!own || repost) continue;
  const more = [...a.querySelectorAll('button, [role=button]')].find(b => (b.getAttribute('aria-label') || '').trim() === 'More');
  if (more) { more.scrollIntoView({block: 'center'}); return more; }
}
return null;"""

MENU_JS = r"""
const m = document.querySelector('[role=menu]');
if (!m) return null;
return [...m.querySelectorAll('[role=menuitem]')].map(i => (i.innerText || '').trim());"""

d = x_poster.get_driver()
try:
    d.switch_to.window(d.window_handles[-1])
except Exception:
    pass
res = {"handle": handle}
lf.goto(d, "https://x.com/home")
res["logged_in"] = lf.logged_in_handle(d)
lf.goto(d, f"https://x.com/{handle}")
res["blocked"] = lf.blocked(d)
lf.pause(3, 6)
btn = d.execute_script(FIRST_POST_MORE_JS, handle)
res["post_more_found"] = bool(btn)
if btn:
    lf.pause(0.8, 1.6)
    from selenium.webdriver.common.action_chains import ActionChains
    ActionChains(d).move_to_element(btn).pause(random.uniform(0.6, 1.8)).click().perform()
    lf.pause(1.5, 2.5)
    res["menu"] = d.execute_script(MENU_JS)
    item = d.execute_script("return [...document.querySelectorAll('[role=menu] [role=menuitem]')].find(i => /add\\/remove from lists/i.test(i.innerText||'')) || null")
    if item:
        lf.pause(0.6, 1.8)
        ActionChains(d).move_to_element(item).pause(random.uniform(0.6, 1.8)).click().perform()
        lf.pause(3, 5)
        res["dialog"] = d.execute_script(r"""
          const dl = document.querySelector('[role=dialog]'); if (!dl) return null;
          const rows = [...dl.querySelectorAll('[role=checkbox], [aria-checked], [role=listitem], [data-testid]')].slice(0, 40)
            .map(e => ({role: e.getAttribute('role'), checked: e.getAttribute('aria-checked'), tid: e.getAttribute('data-testid'),
                        label: e.getAttribute('aria-label'), txt: (e.innerText||'').trim().slice(0, 60)}));
          const btns = [...dl.querySelectorAll('button, [role=button]')].map(b => ((b.getAttribute('aria-label')||'') + ' | ' + (b.innerText||'').trim()).slice(0, 50));
          return {text: (dl.innerText||'').slice(0, 600), rows: rows, buttons: btns};""")
        d.save_screenshot(os.path.join(lf.LOGS_DIR, "probe_list_dialog.png"))
        closed = d.execute_script("const b=[...document.querySelectorAll('[role=dialog] button, [role=dialog] [role=button]')].find(x => /^close$/i.test(x.getAttribute('aria-label')||'')); if (b) {b.click(); return true;} return false;")
        res["dialog_closed_with_X"] = closed
        lf.pause(1.5, 2.5)
    from selenium.webdriver.common.keys import Keys
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    lf.pause(1, 2)
res["menu_closed"] = d.execute_script("return !document.querySelector('[role=menu]')")
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps(res, indent=1))
try:
    d.quit()
except Exception:
    pass
x_poster._driver = None
os.system(f"pkill -f -- '-profile {os.path.join(lf.ROOT_DIR, 'firefox_profile')}'")
