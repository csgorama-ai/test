"""Zoho Recruit: test the apply flow on ~10 jobs across several companies. Never fills or submits.

For each job: open it, click Apply Now, choose 'Fill Manually' (never LinkedIn / Indeed), then record
whether a captcha appears and which fields are required. One line of results per job.
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
SITES = sys.argv[1:] or ["https://ommincorp.zohorecruit.com/careers",
                         "https://basecampdata.zohorecruit.com/careers",
                         "https://forcierconsulting.zohorecruit.com/careers"]
PER_SITE, TOTAL = 4, 4


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    found = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                size = f"{int(bb['width'])}x{int(bb['height'])}" if bb else "hidden"
            except Exception:
                size = "?"
            found.append(f"{re.sub(r'https?://([^/]+).*', r'\1', fr.url)} {size}")
    for fr in pg.frames:
        try:
            n = fr.locator("input[name*=captcha i]:visible, input[id*=captcha i]:visible, img[src*=captcha i]:visible, img[id*=captcha i]:visible").count()
        except Exception:
            n = 0
        if n:
            found.append(f"captcha field x{n}")
    return found


REQ = """() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => (e.type === 'file' || e.getBoundingClientRect().width > 0) && e.type !== 'hidden')
  .map(e => { const row = e.closest('tr, .form-group, .zrsite_field, div');
     const l = (e.labels && e.labels[0] && e.labels[0].innerText) || (row && row.innerText) || e.name || e.id || '';
     const req = e.required || e.getAttribute('aria-required') === 'true' || /\\*/.test(l.slice(0, 80)) || /mand|req/i.test(e.className);
     return {label: l.replace(/\\s+/g, ' ').trim().slice(0, 45), type: e.type || e.tagName, req}; })"""

results = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    for site in SITES:
        if len(results) >= TOTAL:
            break
        try:
            pg.goto(site, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(6000)
        except Exception as e:
            log("site failed:", site, str(e)[:80]); continue
        jobs, seen = [], set()
        for fr in pg.frames:
            try:
                for t, h in fr.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' '), a.href])
                        .filter(x => x[0] && /PortalDetail|jobid=|\\/jobs\\/Careers\\//i.test(x[1]))"""):
                    m = re.search(r"jobid=(\d+)|Careers/(\d+)", h)
                    key = m.group(1) or m.group(2) if m else h
                    if key not in seen:
                        seen.add(key); jobs.append((t, h))
            except Exception:
                pass
        log(f"{site}: {len(jobs)} jobs found")
        for title, href in jobs[:PER_SITE]:
            if len(results) >= TOTAL:
                break
            r = {"site": re.sub(r"https?://([^/]+).*", r"\1", site), "job": title[:40], "url": href}
            try:
                pg.goto(href, wait_until="domcontentloaded", timeout=60000)
                pg.wait_for_timeout(5000)
                r["job_title"] = (pg.locator("h1, h2, .job-title, [class*=title]").first.inner_text() or "").strip()[:60] if pg.locator("h1, h2, .job-title, [class*=title]").count() else ""
                r["captcha_job_page"] = captcha(pg)
                ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible, input[type=button]:visible, button:visible, a:visible").filter(
                    has_text=re.compile(r"apply now|^\s*apply\s*$|i.?m interested", re.I))
                if not ap.count():
                    ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible")
                if not ap.count():
                    r["result"] = "no apply button"; results.append(r); log(r); continue
                before = len(ctx.pages)
                ap.first.click()
                pg.wait_for_timeout(4000)
                fm = pg.locator(":is(a,button,input,div,span):visible").filter(has_text=re.compile(r"^\s*Fill Manually\s*$", re.I))
                r["popup"] = "fill_manually" if fm.count() else "none"
                if fm.count():
                    fm.last.click()
                    pg.wait_for_timeout(6000)
                cur = ctx.pages[-1] if len(ctx.pages) > before else pg
                cur.wait_for_timeout(2000)
                r["form_url"] = cur.url[:110]
                r["captcha_form"] = captcha(cur)
                fields = []
                for fr in cur.frames:
                    try:
                        fields += fr.evaluate(REQ)
                    except Exception:
                        pass
                r["n_fields"] = len(fields)
                r["required"] = sorted({f["label"] for f in fields if f["req"]})[:20]
                r["has_resume_field"] = any(f["type"] == "file" for f in fields)
                r["login_wall"] = bool(re.search(r"sign in|log ?in|password", cur.inner_text("body")[:1500], re.I)) and len(fields) < 5
                r["result"] = "CAPTCHA" if r["captcha_form"] else ("login wall" if r["login_wall"] else "form ok")
                cur.screenshot(path=str(OUT / f"zoho_run2_{len(results) + 1:02d}.png"), full_page=True)
                if cur is not pg:
                    cur.close()
            except Exception as e:
                r["result"] = "error: " + str(e).splitlines()[0][:100]
            results.append(r)
            log(f"[{len(results)}] {r['site']} | {r.get('job_title') or r['job']} | {r['result']} | captcha={r.get('captcha_form')} | fields={r.get('n_fields')} | resume={r.get('has_resume_field')}")
    b.close()

(OUT / "zoho_results_run2.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
ok = sum(1 for r in results if r["result"] == "form ok")
cap = sum(1 for r in results if r["result"] == "CAPTCHA")
log(f"SUMMARY: {len(results)} jobs tested | form ok={ok} | captcha={cap} | other={len(results) - ok - cap}")

