"""List all jobs on Zoho careers sites, mark those matching the Workday title rules, and dump the form
fields (label / name / type / required / options) of each matching job's 'Fill Manually' form. Never submits."""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
ST = json.loads((Path(__file__).resolve().parents[2] / "config" / "search_terms.json").read_text(encoding="utf-8"))
INC = re.compile("|".join(re.escape(k) for k in ST["apply_title_keywords"]), re.I)
EXC = re.compile("|".join(re.escape(k) for k in ST["apply_title_exclude"]), re.I)
SITES = sys.argv[1:] or ["https://basecampdata.zohorecruit.com/careers", "https://forcierconsulting.zohorecruit.com/careers",
                         "https://increff.zohorecruit.com/careers"]

FIELDS = r"""() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => e.type !== 'hidden' && (e.type === 'file' || e.getBoundingClientRect().width > 0))
  .map(e => { let l = (e.labels && e.labels[0] && e.labels[0].innerText) || '';
     if (!l) { let n = e; for (let k = 0; k < 4 && n && !l; k++) { n = n.parentElement;
               const c = n && n.querySelector('label, .zrsite_label, .label, span'); if (c && c.innerText.trim()) l = c.innerText; } }
     return {label: l.replace(/\s+/g, ' ').trim().slice(0, 90), name: e.name || '', id: e.id || '', type: e.type || e.tagName.toLowerCase(),
             req: !!(e.required || e.getAttribute('aria-required') === 'true' || /\*/.test(l)),
             options: e.tagName === 'SELECT' ? [...e.options].map(o => o.text.trim()).slice(0, 15) : undefined}; })"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def job_links(pg):
    out, seen = [], set()
    for fr in pg.frames:
        try:
            for t, h in fr.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' '), a.href])
                    .filter(x => x[0] && /PortalDetail|jobid=|\\/jobs\\/Careers\\//i.test(x[1]))"""):
                m = re.search(r"jobid=(\d+)|Careers/(\d+)", h)
                key = (m.group(1) or m.group(2)) if m else h
                if key not in seen:
                    seen.add(key); out.append((t, h))
        except Exception:
            pass
    return out


report = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    for site in SITES:
        pg.goto(site, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(6000)
        jobs = job_links(pg)
        host = re.sub(r"https?://([^/]+).*", r"\1", site)
        report[host] = []
        log(f"== {host}: {len(jobs)} jobs")
        for t, h in jobs:
            pg.goto(h, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(3500)
            title = pg.locator("h1, h2").first.inner_text().strip().split("\n")[0][:80] if pg.locator("h1, h2").count() else t
            body = pg.inner_text("body")[:2500]
            loc = (re.search(r"(Remote Job|Bangalore|Bengaluru|Pune|Mumbai|Hyderabad|Chennai|Delhi|India|Pakistan|USA|United States|UK|Dubai)", body, re.I) or [None, ""])[1] if True else ""
            match = bool(INC.search(title)) and not EXC.search(title)
            entry = {"title": title, "url": h, "location_hint": loc, "matches_rules": match}
            print(f"   {'MATCH' if match else '     '} {title[:70]!r} [{loc}]", flush=True)
            if match:
                ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible, input[type=button]:visible, button:visible, a:visible").filter(
                    has_text=re.compile(r"apply now|^\s*apply\s*$|i.?m interested", re.I))
                if not ap.count():
                    ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible")
                if ap.count():
                    ap.first.click(); pg.wait_for_timeout(3500)
                    fm = pg.locator(":is(a,button,input,div,span):visible").filter(has_text=re.compile(r"^\s*Fill Manually\s*$", re.I))
                    if fm.count():
                        fm.last.click(); pg.wait_for_timeout(5000)
                    cur = ctx.pages[-1]
                    fields = []
                    for fr in cur.frames:
                        try:
                            fields += fr.evaluate(FIELDS)
                        except Exception:
                            pass
                    entry["form_url"] = cur.url
                    entry["fields"] = fields
                    entry["captcha_field"] = any(re.search("captcha", f["name"] + f["id"] + f["label"], re.I) for f in fields)
                    for f in fields:
                        print(f"        {'REQ' if f['req'] else '   '} {f['type']:10s} {f['label'][:60]!r} name={f['name']} id={f['id']}"
                              + (f" options={f['options'][:8]}" if f.get("options") else ""), flush=True)
                    if cur is not pg:
                        cur.close()
            report[host].append(entry)
    b.close()
(OUT / "zoho_jobs_and_fields.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
log("saved", OUT / "zoho_jobs_and_fields.json")
