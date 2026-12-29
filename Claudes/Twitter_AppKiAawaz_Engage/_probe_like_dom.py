# 2026-12-28 diagnosis (read-only, no clicks): why X likes show "like not confirmed".
# Opens the @AppKiAawaz Likes tab ONCE, reads the action-button attributes of the first posts, saves a screenshot.
import json, sys, time, random
sys.path.insert(0, "/Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts")
import post_msedcl_complaint as xb

NOT_CONFIRMED = ["/AAPPunjab/status/2137108280136908926", "/msisodia/status/2137461731710652624",
                 "/BhagwantMann/status/2136395203028373723", "/msisodia/status/2136762134054760785"]
DUMP_JS = r"""
const out = [];
for (const a of [...document.querySelectorAll('article')].slice(0, 6)) {
  const st = [...a.querySelectorAll('a[href*="/status/"]')].map(l => l.getAttribute('href'))
              .find(h => /^\/[A-Za-z0-9_]+\/status\/\d+$/.test(h || ''));
  const btns = [...a.querySelectorAll('button, [role=button]')].map(b => ({
      label: b.getAttribute('aria-label'), testid: b.getAttribute('data-testid'),
      pressed: b.getAttribute('aria-pressed'), text: (b.innerText || '').trim().slice(0, 20)}))
      .filter(b => /like|heart/i.test((b.label || '') + ' ' + (b.testid || '')) || b.pressed !== null);
  out.push({status: st, buttons: btns});
}
return out;"""

d = xb.brave_driver()
if not d:
    print("Edge / X not available"); sys.exit(1)
try:
    d.execute_script("window.location.href = arguments[0];", "https://x.com/AppKiAawaz/likes")
    time.sleep(random.uniform(9, 14))
    rows = d.execute_script(DUMP_JS) or []
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    hrefs = set(d.execute_script("return [...document.querySelectorAll('article a[href*=\"/status/\"]')].map(a => a.getAttribute('href'))") or [])
    for s in NOT_CONFIRMED:
        print("in Likes tab:" if s in hrefs else "NOT in Likes tab (first screen):", s)
    p = "/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage/logs/_probe_likes_tab.png"
    d.save_screenshot(p); print("screenshot", p)
finally:
    time.sleep(random.uniform(2, 4))
    xb.close_brave(d)
