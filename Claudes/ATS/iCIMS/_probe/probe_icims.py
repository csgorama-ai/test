"""Open an iCIMS job, click Apply, report captcha + fields at each screen. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
JOB = sys.argv[1]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:90] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare|arkose", f.url, re.I)]
    vis = []
    for fr in pg.frames:
        if re.search(r"bframe|hcaptcha.*challenge|turnstile|checkbox", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40:
                    vis.append(f"{fr.url[:50]} {int(bb['width'])}x{int(bb['height'])}")
            except Exception:
                pass
    return {"frames": frames, "visible": vis}


FIELDS = """() => { const out = [];
  const walk = (doc) => doc.querySelectorAll('input,select,textarea,button').forEach(e => {
    if (e.type !== 'file' && e.getBoundingClientRect().width === 0) return;
    const l = e.labels && e.labels[0] ? e.labels[0].innerText.trim() : '';
    out.push([e.tagName, e.type || '', e.id || '', e.name || '', (l || e.getAttribute('aria-label') || e.placeholder || e.innerText || e.value || '').trim().replace(/\\s+/g,' ').slice(0,50), e.required ? 'REQ' : ''].join(' | ')); });
  walk(document); return out; }"""


def report(pg, tag):
    log(f"[{tag}] url={pg.url[:120]}")
    log(f"[{tag}] captcha={captcha(pg)}")
    for fr in [pg.main_frame] + [f for f in pg.frames if "icims" in f.url and f != pg.main_frame]:
        try:
            rows = fr.evaluate(FIELDS)
        except Exception:
            continue
        if rows:
            log(f"[{tag}] frame {fr.url[:80]}")
            for r in rows[:30]:
                print("     ", r, flush=True)
    log(f"[{tag}] text: " + pg.inner_text("body")[:500].replace("\n", " / "))
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(7000)
    for name in ("Reject All", "Decline", "Reject", "Accept All"):
        bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
        if bt.count():
            bt.first.click(); pg.wait_for_timeout(1000); break
    report(pg, "1_job")
    ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"\bapply\b", re.I))
    log("apply buttons:", [t.strip()[:30] for t in ap.all_inner_texts()][:5])
    if ap.count():
        ap.first.click()
        pg.wait_for_timeout(9000)
        if len(pg.context.pages) > 1:
            pg = pg.context.pages[-1]; pg.wait_for_timeout(5000)
        report(pg, "2_after_apply")
        if "--email" in sys.argv:
            import json
            A = json.loads((Path(__file__).resolve().parents[2] / "config" / "applicant.json").read_text(encoding="utf-8"))
            fr = next((f for f in pg.frames if "in_iframe=1" in f.url and "login" in f.url), pg.main_frame)
            fr.locator("#email").fill(A["email"])
            fr.locator("#accept_privacy").check()
            pg.wait_for_timeout(800)
            fr.locator("#enterEmailSubmitButton").click()
            pg.wait_for_timeout(10000)
            report(pg, "3_after_email")
            fr2 = next((f for f in pg.frames if "icims.com" in f.url and "in_iframe=1" in f.url), pg.main_frame)
            log("[3] iframe url:", fr2.url[:120])
            try:
                log("[3] iframe text:", fr2.locator("body").inner_text()[:900].replace("\n", " / "))
            except Exception as e:
                log("[3] iframe text error", e)
    b.close()
