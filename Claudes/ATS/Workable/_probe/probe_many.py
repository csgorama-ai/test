"""Workable: open ~10 jobs (different companies), reach the apply form, report captcha + required fields. Never submits."""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
found = json.loads((OUT / "workable_search.json").read_text(encoding="utf-8"))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10

# one job per company (company = text after the last '-at-' in the slug)
picked, companies = [], set()
for h in found:
    m = re.search(r"-at-([^/?]+)$", h)
    comp = m.group(1) if m else h
    if comp not in companies:
        companies.add(comp); picked.append((comp, h))
picked = picked[:N]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    out = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                sz = f"{int(bb['width'])}x{int(bb['height'])}" if bb else "0x0"
            except Exception:
                sz = "?"
            out.append(re.sub(r"https?://([^/]+).*", r"\1", fr.url) + " " + sz)
    if pg.locator("input[name*=captcha i], [class*=captcha i]:visible, [id*=captcha i]:visible").count():
        out.append("captcha element")
    return out


FIELDS = r"""() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => e.type !== 'hidden' && (e.type === 'file' || e.getBoundingClientRect().width > 0))
  .map(e => { const lab = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || e.name || '';
     return {label: lab.replace(/\s+/g,' ').trim().slice(0, 70), type: e.type || e.tagName.toLowerCase(),
             req: !!(e.required || e.getAttribute('aria-required') === 'true' || /\*/.test(lab))}; })"""

results = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    for i, (comp, view) in enumerate(picked, 1):
        r = {"n": i, "company": comp, "view": view}
        try:
            pg.goto(view, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(5000)
            for name in ("Accept all", "Accept All", "Decline", "Reject all"):
                bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
                if bt.count():
                    bt.first.click(); pg.wait_for_timeout(600); break
            ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( now| for this job)?\s*$", re.I))
            if not ap.count():
                r["result"] = "no apply button"; results.append(r); log(r); continue
            before = len(ctx.pages)
            ap.first.click()
            pg.wait_for_timeout(6000)
            cur = ctx.pages[-1] if len(ctx.pages) > before else pg
            if "/apply" not in cur.url:
                ap2 = cur.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( now| for this job)?\s*$", re.I))
                if ap2.count():
                    ap2.first.click(); cur.wait_for_timeout(6000)
            for name in ("Accept all", "Accept All", "Decline"):
                bt = cur.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
                if bt.count():
                    bt.first.click(); cur.wait_for_timeout(600); break
            r["apply_url"] = cur.url[:120]
            r["title"] = (cur.title() or "")[:70]
            r["captcha"] = captcha(cur)
            fields = cur.evaluate(FIELDS)
            r["n_fields"] = len(fields)
            r["required"] = [f["label"] for f in fields if f["req"]][:25]
            r["resume"] = any(f["type"] == "file" for f in fields)
            vis = [c for c in r["captcha"] if not c.endswith(" 0x0") and "hidden" not in c]
            r["result"] = ("CAPTCHA " + "; ".join(r["captcha"])) if r["captcha"] else ("form ok" if fields else "no form")
            cur.screenshot(path=str(OUT / f"wk_{i:02d}.png"), full_page=True)
            if cur is not pg:
                cur.close()
        except Exception as e:
            r["result"] = "error: " + str(e).splitlines()[0][:100]
        results.append(r)
        log(f"[{i}] {comp[:30]:30s} | {r['result'][:70]} | fields={r.get('n_fields')} | resume={r.get('resume')} | {r.get('apply_url','')[:70]}")
    b.close()
(OUT / "workable_probe_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
log("SUMMARY:", {k: sum(1 for r in results if r["result"].startswith(k)) for k in ("form ok", "CAPTCHA", "no", "error")})
